"""Bringing a learner's Anki decks over: what they know, and their own words.

The file is read again for the import, and matched again: what the page sends
back only says what the learner decided about it, by the names Anki uses.

Reviews become answers in the schedule and nowhere else (``ImportedReview``).
"""

from __future__ import annotations

import asyncio
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import BinaryIO

from kanjibase.core.config import get_settings as kanjibase_settings
from kanjibase.external.reference import get_reference

from app.core.config import Settings
from app.exercises.base import FULL_CREDIT, PARTIAL_CREDIT
from app.models.anki import (
    AnkiAction, AnkiChoices, AnkiCounts, AnkiDeckChoice, AnkiDeckFound, AnkiFields, AnkiNoteTypeFound, AnkiPreview,
    AnkiResult, AnkiUnsure,
)
from app.models.user import User
from app.models.word import KanjiBaseWord
from app.repositories.deck_repository import DeckRepository
from app.repositories.deck_words_repository import DeckWordsRepository, LibraryWord
from app.repositories.schedule_repository import Imported, ScheduleRepository
from app.services import kanjibase_words
from app.services.anki_match import (
    Dictionary,
    KanjiBaseWords,
    KnownWord,
    Match,
    Roles,
    field_markup,
    guess_roles,
    match_note,
    skill_of,
)
from app.services.anki_package import Card, Deadline, Note, Text, read_package
from app.services.deck_catalog import DeckCatalog
from app.services.deck_io import KANA_SECTION, ParsedDeck, ParsedKanji, ParsedVocab
from app.services.furigana import parse_tango
from app.services.kana import is_kanji, to_hiragana
from app.services.kanjibase_copies import FITS, OrderWords
from app.services.schedule_service import ScheduleService

#: How many words the learner is asked about at once.
MAX_ASKED = 200
_CREDIT = {1: 0.0, 2: PARTIAL_CREDIT, 3: FULL_CREDIT, 4: FULL_CREDIT}
#: Before Anki existed: a clock that was wrong.
_EARLIEST = datetime(2006, 1, 1, tzinfo=timezone.utc)
_TITLE_LENGTH = 64
#: Fields of a card kept as notes on its word, and the longest label: a text
#: field is already capped in lines and their length (``anki_package``).
_NOTES_A_WORD = 20
_NOTE_LABEL = 64

#: Reading and matching keep a processor busy and hold a whole collection.
_one_at_a_time = asyncio.Semaphore(1)
#: KanjiBase's words, with the address and the merge they are from.
_words: tuple[str, int | None, KanjiBaseWords] | None = None

Spelling = tuple[str, str]


@dataclass
class Found:
    """One note, in one of the decks its cards are in."""

    note: Note
    deck: str
    cards: list[Card]
    roles: Roles
    match: Match


class AnkiImport:
    def __init__(
        self, catalog: DeckCatalog, decks: DeckRepository, deck_words: DeckWordsRepository, answers: ScheduleRepository,
        schedules: ScheduleService, settings: Settings,
    ) -> None:
        self._catalog = catalog
        self._deck_words = deck_words
        self._decks = decks
        self._answers = answers
        self._schedules = schedules
        self._settings = settings

    async def preview(self, user: User, files: list[BinaryIO], choices: AnkiChoices) -> AnkiPreview:
        """``AnkiPackageError`` for a file that cannot be read, ``LibrarySyncError`` without KanjiBase."""
        found = await self._find(files, choices)
        mine = await self._decks.own_words(uuid.UUID(user.id))
        orders = OrderWords(await self._deck_words.library_words())
        decks: dict[str, list[Found]] = defaultdict(list)
        for one in found:
            decks[one.deck].append(one)
        unsure = [one for one in found if one.match.state == "unsure" and _spelling(one) not in mine]
        return AnkiPreview(
            decks=[_deck_found(name, notes, mine, orders) for name, notes in sorted(decks.items())],
            unsure=[_asked(one) for one in unsure[:MAX_ASKED]],
            note_types=_note_types(found),
            has_reviews=any(card.reviews for one in found for card in one.cards),
        )

    async def run(self, user: User, files: list[BinaryIO], choices: AnkiChoices) -> AnkiResult:
        found = await self._find(files, choices)
        owner = uuid.UUID(user.id)
        mine = await self._decks.own_words(owner)
        orders = OrderWords(await self._deck_words.library_words())
        by_deck: dict[str, list[Found]] = defaultdict(list)
        for one in found:
            by_deck[one.deck].append(one)

        made: list[str] = []
        wanted: list[Found] = []
        for name, notes in by_deck.items():
            choice = choices.decks.get(name) or AnkiDeckChoice(action=_deck_found(name, notes, mine, orders).suggested)
            if choice.action == "skip":
                continue
            wanted.extend(notes)
            if choice.action in ("deck", "kanjibase"):
                if choice.action == "kanjibase":
                    # KanjiBase's deck has the rest.
                    notes = [one for one in notes if one.match.state != "kanji" and not _in_order(one, orders) and _spelling_of(one) not in mine]
                parsed = _as_deck(notes, (choice.title or "").strip() or _title(name), choice.language or choices.language)
                if parsed.vocab_count:
                    deck = await self._catalog.import_parsed(parsed, owner_id=user.id)
                    made.append(deck.title)
                    for word in deck.vocab:
                        mine.setdefault((word.surface, to_hiragana(word.reading)), word.kb_entity_id or word.id)

        reviews = list(_reviews(wanted, mine))
        added = await self._answers.add_imported(owner, reviews)
        if added:
            await self._schedules.rebuild(owner)
        return AnkiResult(decks=made, reviews=added, items=len({review.item for review in reviews}))

    async def _find(self, files: list[BinaryIO], choices: AnkiChoices) -> list[Found]:
        words = await self._kanjibase_words()
        async with _one_at_a_time:
            return await asyncio.to_thread(_find, files, choices, words, self._settings.anki_max_unpacked_bytes)

    async def _kanjibase_words(self) -> KanjiBaseWords:
        global _words
        async with kanjibase_words.client_for(self._settings, timeout=30.0) as client:
            head = await client.head()
            if _words is None or _words[:2] != (self._settings.kanjibase_url, head):
                # It refuses to export while nothing was ever merged.
                export = await client.export() if head is not None else {}
                _words = (self._settings.kanjibase_url, head, KanjiBaseWords(export))
        return _words[2]


def _find(files: list[BinaryIO], choices: AnkiChoices, words: KanjiBaseWords, max_unpacked: int) -> list[Found]:
    deadline = Deadline()
    cards = combined([read_package(file, max_unpacked=max_unpacked, deadline=deadline) for file in files])
    settings = kanjibase_settings()
    dictionary: Dictionary = get_reference(settings.data_dir, settings.primary_language).readings_of

    notes = {card.note.guid: card.note for card in cards}
    by_type: dict[int, list[Note]] = defaultdict(list)
    for note in notes.values():
        by_type[note.type.id].append(note)
    roles = {}
    for type_id, some in by_type.items():
        deadline.check()
        chosen = choices.fields.get(str(type_id))
        roles[type_id] = Roles(**chosen.model_dump()) if chosen else guess_roles(some[0].type, some)
    matches = {}
    for guid, note in notes.items():
        deadline.check()
        matches[guid] = _decided(match_note(note, roles[note.type.id], words, dictionary), guid, choices, words)
    groups: dict[tuple[str, str], list[Card]] = defaultdict(list)
    for card in cards:
        groups[card.deck, card.note.guid].append(card)
    return [
        Found(some[0].note, deck, some, roles[some[0].note.type.id], matches[guid]) for (deck, guid), some in groups.items()
    ]


def combined(exports: list[list[Card]]) -> list[Card]:
    """The cards of several exports as one: a note is the same by Anki's id.

    One of them can have the text another lost, and each may have reviews of
    its own. A card is in the deck the first file has it in.
    """
    cards: dict[tuple[str, int], Card] = {}
    for card in (card for export in exports for card in export):
        key = (card.note.guid, card.place)
        known = cards.get(key)
        if known is None:
            cards[key] = card
            continue
        reviews = {review.id: review for review in (*known.reviews, *card.reviews)}
        if not _has_text(known.note) and _has_text(card.note):
            known = replace(card, deck=known.deck)
        cards[key] = replace(known, reviews=[reviews[number] for number in sorted(reviews)])
    return list(cards.values())


def _has_text(note: Note) -> bool:
    return any(text.lines for text in note.fields.values())


def _decided(match: Match, guid: str, choices: AnkiChoices, words: KanjiBaseWords) -> Match:
    """With what the learner said about a word that could be several."""
    if match.state != "unsure" or guid not in choices.words:
        return match
    picked = choices.words[guid]
    if picked is None:
        complete = match.own is not None and match.own.reading and match.own.meaning
        return replace(match, state="own" if complete else "incomplete")
    known = words.of_id(picked)
    return replace(match, state="known", known=known) if known else match


# -- the preview -------------------------------------------------------------
_COUNTED = {"known": "recognised", "kanji": "recognised", "phrase": "phrases"}


def _deck_found(name: str, notes: list[Found], mine: dict[Spelling, str], orders: OrderWords) -> AnkiDeckFound:
    counts = Counter(
        "recognised" if _item(one, mine) else _COUNTED.get(one.match.state, one.match.state) for one in notes
    )
    recognised = [one for one in notes if _item(one, mine)]
    # Of what has any text a deck could use.
    usable = counts["recognised"] + counts["unsure"] + counts["own"]
    usable_words = {_spelling_of(one): _in_order(one, orders) for one in notes if _spelling_of(one)[0]}
    order = orders.best(list(usable_words.values()))
    there = [word for words in usable_words.values() for word in words if word.deck_id == order]
    copy = bool(there) and len(there) >= FITS * len(usable_words)
    suggested: AnkiAction = (
        "skip" if usable == 0
        else "kanjibase" if copy
        else "progress" if counts["recognised"] >= FITS * usable
        else "deck"
    )
    return AnkiDeckFound(
        name=name,
        notes=len(notes),
        reviews=_count_reviews(recognised),
        all_reviews=_count_reviews(notes),
        counts=AnkiCounts(**counts),
        suggested=suggested,
        kanjibase=orders.units(there) if copy else [],
        extra=len(usable_words) - len(there),
        note_types=sorted({str(one.note.type.id) for one in notes}),
    )


def _count_reviews(notes: Iterable[Found]) -> int:
    return sum(len(card.reviews) for one in notes for card in one.cards)


def _asked(one: Found) -> AnkiUnsure:
    own, candidates = one.match.own, one.match.candidates
    return AnkiUnsure(
        note=one.note.guid,
        deck=one.deck,
        surface=own.surface if own else candidates[0].surface,
        reading=own.reading if own else "",
        meaning=own.meaning if own else "",
        candidates=[_public(word) for word in candidates],
    )


def _public(word: KnownWord) -> KanjiBaseWord:
    return KanjiBaseWord(
        kb_entity_id=word.id, tango=word.tango, surface=word.surface, reading=word.reading,
        segments=parse_tango(word.tango), meanings=word.meanings, labels=list(word.labels), exact=False,
    )


def _note_types(found: list[Found]) -> list[AnkiNoteTypeFound]:
    """Those whose cards had to be read: the packs' own need no fields."""
    shown: dict[int, Found] = {}
    for one in found:
        if one.match.own is not None:
            shown.setdefault(one.note.type.id, one)
    return [
        AnkiNoteTypeFound(
            id=str(type_id),
            name=one.note.type.name,
            fields={name: text.flat[:80] for name, text in one.note.fields.items()},
            chosen=AnkiFields(**one.roles._asdict()),
        )
        for type_id, one in shown.items()
    ]


# -- the import --------------------------------------------------------------
def _spelling(one: Found) -> Spelling:
    own = one.match.own
    return (own.surface, to_hiragana(own.reading)) if own else ("", "")


def _spelling_of(one: Found) -> Spelling:
    """As a deck would have it: KanjiBase's text for a word it has."""
    known = one.match.known
    if one.match.state == "known" and known is not None:
        return known.surface, to_hiragana(known.reading)
    return _spelling(one) if one.match.state in ("own", "unsure") else ("", "")


def _in_order(one: Found, orders: OrderWords) -> list[LibraryWord]:
    known = one.match.known
    if one.match.state == "known" and known is not None:
        return orders.find(known.id, known.surface, known.reading)
    return orders.find(None, *_spelling(one)) if one.match.own else []


def _item(one: Found, mine: dict[Spelling, str]) -> str | None:
    """What the schedule calls it; ``None`` for what is in no deck here."""
    match = one.match
    if match.state == "known" and match.known is not None:
        return f"word:{match.known.id}"
    if match.state == "kanji":
        return f"kanji:{match.kanji}"
    word = mine.get(_spelling(one))
    return f"word:{word}" if word else None


def _reviews(found: list[Found], mine: dict[Spelling, str]) -> Iterable[Imported]:
    latest = datetime.now(timezone.utc) + timedelta(minutes=5)
    for one in found:
        item = _item(one, mine)
        if item is None:
            continue
        for card in one.cards:
            reverse = one.match.reverse
            skill = skill_of(card.front, one.roles) if reverse is None else "recall" if reverse else "meaning"
            for review in card.reviews:
                at = _moment(review.id)
                if at is not None and _EARLIEST <= at <= latest:
                    yield Imported(review.id, item, skill, at, _CREDIT[review.ease])


def _moment(milliseconds: int) -> datetime | None:
    try:
        return datetime.fromtimestamp(milliseconds / 1000, timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def _title(name: str) -> str:
    """``KanTanJi::Elementary 2`` is Elementary 2 of KanTanJi; the end of a long name says the most."""
    return name.replace("::", " · ")[-_TITLE_LENGTH:].strip(" ·") or "Anki"


def _as_deck(found: list[Found], title: str, language: str) -> ParsedDeck:
    """The words, each once and under its first kanji, and the kanji."""
    sections: dict[str, ParsedKanji] = {}
    seen: set[Spelling] = set()

    def section(character: str) -> ParsedKanji:
        kana = character == KANA_SECTION
        # Its readings and meaning are KanjiBase's, as for a word added here.
        return sections.setdefault(
            character, ParsedKanji(character=character, kana=kana, library_readings=not kana, library_meaning=not kana)
        )

    for one in sorted(found, key=lambda one: one.note.id):
        if one.match.state == "kanji":
            section(one.match.kanji)
            continue
        word = _as_word(one.match, language)
        if word is None or (word.surface, to_hiragana(word.reading)) in seen:
            continue
        seen.add((word.surface, to_hiragana(word.reading)))
        notes = _fields_as_notes(one.note, one.roles)
        if notes:
            word.notes = {language: notes}
        section(next((char for char in word.surface if is_kanji(char)), KANA_SECTION)).vocab.append(word)
    return ParsedDeck(slug="anki", title=title, entries=list(sections.values()))


def _fields_as_notes(note: Note, roles: Roles) -> list[dict[str, str | int]]:
    """The fields of a note no part of the word took, in the note type's order:
    each a note labelled with the field's name, its text in the app's markup."""
    taken = {roles.word, roles.reading, roles.meaning}
    untaken = [name for name in note.type.fields if name not in taken and note.fields.get(name, Text()).lines]
    return [
        {"label": name[:_NOTE_LABEL], "text": field_markup(note.fields[name]), "format": "markup", "significance": place}
        for place, name in enumerate(untaken[:_NOTES_A_WORD])
    ]


def _as_word(match: Match, language: str) -> ParsedVocab | None:
    known, own = match.known, match.own
    if match.state == "known" and known is not None:
        # The learner's meaning where KanjiBase has none in its language.
        meanings = {**({language: own.meaning} if own and own.meaning else {}), **known.meanings}
        if not meanings:
            return None
        return ParsedVocab(
            tango_raw=known.tango, surface=known.surface, reading=known.reading, imi=next(iter(meanings.values())),
            segments=[segment.model_dump() for segment in parse_tango(known.tango)], kb_entity_id=known.id,
            meanings=meanings, labels=list(known.labels),
        )
    if match.state in ("own", "unsure") and own is not None and own.reading and own.meaning:
        return ParsedVocab(
            tango_raw=own.tango, surface=own.surface, reading=own.reading, imi=own.meaning,
            segments=[segment.model_dump() for segment in parse_tango(own.tango)], meanings={language: own.meaning},
        )
    return None
