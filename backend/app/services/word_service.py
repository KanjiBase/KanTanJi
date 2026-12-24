"""Adding a word met somewhere else to a deck of one's own."""

from __future__ import annotations

import logging

from app.core.config import Settings
from app.models.sync import WordAdd
from app.models.user import User
from app.models.word import KanjiBaseChoice, KanjiBaseWord, WordLookup
from app.services import kanjibase_words
from app.services.deck_catalog import DeckCatalog
from app.services.deck_io import ParsedVocab
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services.kana import contains_kanji
from app.services.library_sync import LibrarySyncError

logger = logging.getLogger(__name__)

#: As many characters as a word's row holds.
MAX_SURFACE, MAX_READING = 64, 128


class WordError(Exception):
    """A word that cannot be added."""


class WordService:
    def __init__(self, catalog: DeckCatalog, settings: Settings) -> None:
        self._catalog = catalog
        self._settings = settings

    async def lookup(self, query: str) -> WordLookup:
        """What KanjiBase has; ``LibrarySyncError`` when it cannot be asked."""
        async with kanjibase_words.client_for(self._settings) as client:
            return await kanjibase_words.lookup(client, query)

    async def add(self, user: User, op: WordAdd) -> None:
        own = _own_word(op)
        await self._catalog.add_word(
            str(op.deck_id),
            user.id,
            _with_kanjibase(
                own, await self._kanjibase_word(op.kb_entity_id), op.kb_choice, self._settings.library_primary_language
            ),
            word_id=op.word_id,
            new_deck_title=op.new_deck_title,
        )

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


def _own_word(op: WordAdd) -> ParsedVocab:
    tango, meaning = " ".join(op.tango.split()), " ".join(op.meaning.split())
    segments = parse_tango(tango)
    surface, reading = surface_of(segments), reading_of(segments)
    if not surface:
        raise WordError("There was no word to add.")
    if not meaning:
        raise WordError(f"{surface} needs a meaning, so it was not added.")
    if len(surface) > MAX_SURFACE or len(reading) > MAX_READING:
        raise WordError("That is too long for one word, so it was not added.")
    if contains_kanji(reading):
        raise WordError(f"{surface} needs its reading in kana, so it was not added.")
    return ParsedVocab(
        tango_raw=tango,
        surface=surface,
        reading=reading,
        imi=meaning,
        segments=[segment.model_dump() for segment in segments],
        meanings={op.language: meaning},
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
