"""Adding a word met somewhere else to a deck of one's own."""

from __future__ import annotations

import logging
import uuid

from app.core.config import Settings
from app.models.sync import WordAdd
from app.models.user import User
from app.db import models
from app.db.models import WordProposalState
from app.models.deck import RubySegment
from app.models.word import KanjiBaseChoice, KanjiBaseWord, WordLookup, WordPairing, WordPairings
from app.repositories.word_proposal_repository import Waiting, WordProposalRepository
from app.services import kanjibase_words, word_proposals
from app.services.deck_catalog import DeckCatalog
from app.services.deck_io import ParsedVocab
from app.services import furigana_split
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services.furigana_split import split_word
from app.services.item_names import ItemNames
from app.services.kana import contains_kanji
from app.services.library_sync import LibrarySyncError

logger = logging.getLogger(__name__)

#: As many characters as a word's row holds.
MAX_SURFACE, MAX_READING = 64, 128


class WordError(Exception):
    """A word that cannot be added or changed so."""


class WordNotFound(WordError):
    """Not a word in a deck of the user's own."""


class WordService:
    def __init__(
        self, catalog: DeckCatalog, proposals: WordProposalRepository, names: ItemNames, settings: Settings
    ) -> None:
        self._catalog = catalog
        self._proposals = proposals
        self._names = names
        self._settings = settings

    async def lookup(self, query: str) -> WordLookup:
        """What KanjiBase has; ``LibrarySyncError`` when it cannot be asked."""
        async with kanjibase_words.client_for(self._settings) as client:
            return await kanjibase_words.lookup(client, query)

    async def add(self, user: User, op: WordAdd) -> None:
        own = _own_word(op)
        theirs = await self._kanjibase_word(op.kb_entity_id)
        word = _with_kanjibase(own, theirs, op.kb_choice, self._settings.library_primary_language)
        split_word(word, furigana_split.reference())
        word_id = await self._catalog.add_word(
            str(op.deck_id), user.id, word, new_deck_title=op.new_deck_title
        )
        if word_id is None or theirs is not None:
            return
        if op.kb_entity_id is not None:
            # Chosen, but KanjiBase could not be read: the learner is asked again.
            await self._proposals.add(
                vocab_id=word_id, user_id=uuid.UUID(user.id), entity_id=op.kb_entity_id,
                state=WordProposalState.accepted,
            )
        elif op.propose and word_proposals.can_propose(self._settings):
            await self._proposals.add(
                vocab_id=word_id, user_id=uuid.UUID(user.id), entity_id=str(uuid.uuid4()),
                state=WordProposalState.queued,
            )

    async def pairings(self, user: User) -> WordPairings:
        """The learner's words KanjiBase lacked, as far as they are not settled."""
        rows = await self._proposals.unsettled(uuid.UUID(user.id))
        accepted = [row.proposal.entity_id for row in rows if row.proposal.state is WordProposalState.accepted]
        theirs: dict[str, KanjiBaseWord] | None
        try:
            async with kanjibase_words.client_for(self._settings) as client:
                theirs = await kanjibase_words.find_all(client, accepted)
        except LibrarySyncError:
            theirs = None
        return WordPairings(
            can_propose=word_proposals.can_propose(self._settings), words=[_pairing(row, theirs) for row in rows]
        )

    async def pair(self, user: User, word_id: uuid.UUID, entity_id: str | None, choice: KanjiBaseChoice) -> None:
        """Link one of the user's words to KanjiBase's; without an id, leave it as it is for good.

        ``LibrarySyncError`` when KanjiBase cannot be read.
        """
        word = await self._proposals.own_word(uuid.UUID(user.id), word_id)
        if word is None:
            raise WordError("That word was not found.")
        if entity_id is not None:
            await self._link(word, entity_id, choice)
        proposal = await self._proposals.of_word(word_id)
        if proposal is not None:
            proposal.state = WordProposalState.settled
        await self._proposals.commit()

    async def edit(self, user: User, word_id: uuid.UUID, tango: str, meaning: str, language: str) -> None:
        """Correct a word of a deck of the user's own: its text with furigana and its meaning in one
        language. Another text is another word, no longer the KanjiBase one it was linked to."""
        word = await self._proposals.own_word(uuid.UUID(user.id), word_id)
        if word is None:
            raise WordNotFound("That word was not found.")
        checked = _checked(tango, meaning)
        if checked.tango_raw != word.tango_raw:
            word.tango_raw = checked.tango_raw
            word.surface = checked.surface
            word.reading = checked.reading
            word.segments = checked.segments
            word.kb_entity_id = None
        # Corrected or left as it is, the furigana is the learner's now.
        word.furigana_auto = False
        before = dict(word.meanings or {})
        word.meanings = {**before, language: checked.imi}
        # The meaning shown where a language has none, unless it is another language's.
        if word.imi not in {meaning for other, meaning in before.items() if other != language}:
            word.imi = checked.imi
        await self._proposals.commit()

    async def _link(self, word: models.VocabItem, entity_id: str, choice: KanjiBaseChoice) -> None:
        if word.kb_entity_id is not None:
            raise WordError("That word is linked to KanjiBase already.")
        async with kanjibase_words.client_for(self._settings) as client:
            theirs = await kanjibase_words.find(client, entity_id)
        if theirs is None:
            raise WordError("KanjiBase no longer has that word.")
        if choice == "replace":
            meanings = {**(word.meanings or {}), **theirs.meanings}
            word.tango_raw = theirs.tango
            word.surface = theirs.surface
            word.reading = theirs.reading
            word.segments = [segment.model_dump() for segment in theirs.segments]
            word.meanings = meanings
            word.imi = meanings.get(self._settings.library_primary_language) or word.imi
            word.labels = list(dict.fromkeys([*theirs.labels, *(word.labels or [])]))
        word.kb_entity_id = entity_id
        await self._names.linked(str(word.id), entity_id)

    async def _kanjibase_word(self, entity_id: str | None) -> KanjiBaseWord | None:
        """Read again here, so a deck gets KanjiBase's text and not what a device says it is."""
        if entity_id is None:
            return None
        try:
            async with kanjibase_words.client_for(self._settings) as client:
                return await kanjibase_words.find(client, entity_id)
        except LibrarySyncError as exc:
            # The learner's own text is a whole word without it: better that than none.
            logger.warning("A word was added without its KanjiBase one: %s", exc)
            return None


def _pairing(row: Waiting, theirs: dict[str, KanjiBaseWord] | None) -> WordPairing:
    """``theirs`` is ``None`` while KanjiBase cannot be read: then there is nothing to choose from yet."""
    state = "waiting"
    if row.proposal.state is WordProposalState.rejected:
        state = "rejected"
    elif row.proposal.state is WordProposalState.accepted and theirs is not None:
        state = "accepted" if row.proposal.entity_id in theirs else "rejected"
    word = row.word
    return WordPairing(
        vocab_id=str(word.id),
        deck_id=str(row.deck_id),
        deck_title=row.deck_title,
        surface=word.surface,
        reading=word.reading,
        segments=[RubySegment.model_validate(segment) for segment in word.segments],
        meanings=word.meanings or {"": word.imi},
        state=state,
        theirs=(theirs or {}).get(row.proposal.entity_id) if state == "accepted" else None,
    )


def _own_word(op: WordAdd) -> ParsedVocab:
    word = _checked(op.tango, op.meaning)
    word.meanings = {op.language: word.imi}
    return word


def _checked(tango: str, meaning: str) -> ParsedVocab:
    """A word written with furigana and its meaning, as a deck keeps them; ``WordError`` if it cannot be one."""
    tango, meaning = " ".join(tango.split()), " ".join(meaning.split())
    segments = parse_tango(tango)
    surface, reading = surface_of(segments), reading_of(segments)
    if not surface:
        raise WordError("There is no word.")
    if not meaning:
        raise WordError(f"{surface} needs a meaning.")
    if len(surface) > MAX_SURFACE or len(reading) > MAX_READING:
        raise WordError("That is too long for one word.")
    if contains_kanji(reading):
        raise WordError(f"{surface} needs its reading in kana.")
    return ParsedVocab(
        tango_raw=tango,
        surface=surface,
        reading=reading,
        imi=meaning,
        segments=[segment.model_dump() for segment in segments],
    )


def _with_kanjibase(
    own: ParsedVocab, theirs: KanjiBaseWord | None, choice: KanjiBaseChoice, primary_language: str
) -> ParsedVocab:
    if theirs is None:
        return own
    if choice == "keep":
        own.kb_entity_id = theirs.kb_entity_id
        return own
    # A language KanjiBase has no meaning in keeps the learner's.
    meanings = {**own.meanings, **theirs.meanings}
    return ParsedVocab(
        tango_raw=theirs.tango,
        surface=theirs.surface,
        reading=theirs.reading,
        imi=meanings.get(primary_language) or own.imi,
        segments=[segment.model_dump() for segment in theirs.segments],
        kb_entity_id=theirs.kb_entity_id,
        meanings=meanings,
        labels=theirs.labels,
    )
