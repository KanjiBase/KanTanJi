"""Single place that knows about every deck a learner can practise.

Three kinds of deck live side by side, all behind the same interface:

``library``
    A course synced from KanjiBase. Owns its rows, addressed by slug, visible to
    everybody.
``personal``
    Imported by a learner from a JSON or CSV file. Owns its rows, addressed by
    UUID, visible to its owner (and to a class it is shared with) — so an
    ordinary import can neither collide with nor overwrite the shared library.
``custom``
    A selection of kanji and words out of one or more library or personal decks
    the learner can see. Stores references, never copies, so it cannot drift
    from its sources. A custom deck is never a source itself, so references
    are one level deep and cannot loop.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.db.models import CONTENT_KINDS, DeckKind
from app.models.deck import Deck, DeckMeta
from app.core.config import get_settings
from app.repositories.deck_repository import CustomLesson, DeckRepository, DeckUsage, SourceSelection
from app.services.library_match import KanjiChoiceInput, KanjiMatch, apply_choices, match_library
from app.services.deck_io import (
    KANA_SECTION,
    MAX_LESSON_NAME,
    MAX_LESSONS,
    DeckDocumentError,
    ParsedDeck,
    ParsedKanji,
    ParsedVocab,
    deck_to_document,
    is_kanji_character,
    parse_deck_document,
)
from app.services import furigana_split
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services.furigana_split import split_deck

logger = logging.getLogger(__name__)

MAX_TITLE_LENGTH = 64
MAX_DECKS_PER_USER = 50
#: Decks one custom deck may be built from.
MAX_SOURCES = 20


@dataclass
class EditorDocument:
    """What the deck editor opens: the deck, its document and its matches."""

    meta: DeckMeta
    document: list[dict]
    matches: list[KanjiMatch]
    unchanged: int
    language: str
    #: The deck's lessons, in order, as ``{key, name}``.
    lessons: list[dict]


class DeckCatalogError(Exception):
    """Raised when a deck cannot be created, changed or imported."""


class DeckCatalog:
    def __init__(self, session: AsyncSession, decks: DeckRepository) -> None:
        self._session = session
        self._decks = decks

    # -- reading ---------------------------------------------------------
    async def list_for(self, user_id: str | None) -> list[DeckMeta]:
        return await self._decks.metas(_owner_uuid(user_id))

    async def resolve(self, deck_id: str, user_id: str | None) -> Deck | None:
        """A ready-to-use deck, or ``None`` when it does not exist for this user."""
        row = await self._visible_row(deck_id, user_id)
        if row is None:
            return None
        deck = await self._decks.load(row)
        # The repository has no idea who is asking; this layer does.
        owner = _owner_uuid(user_id)
        deck.is_owner = owner is not None and row.owner_id == owner
        return deck

    async def _visible_row(self, deck_id: str, user_id: str | None) -> models.Deck | None:
        row = await self._decks.resolve(deck_id)
        if row is None:
            return None
        if row.kind is DeckKind.library:
            return row
        owner = _owner_uuid(user_id)
        if owner is None:
            return None
        if row.owner_id == owner:
            return row
        # A teacher can share a deck with a class; everyone in it may use it.
        if await self._decks.is_shared_with(row, owner):
            return row
        # Someone else's deck is indistinguishable from a missing one.
        return None

    async def _owned_row(self, deck_id: str, user_id: str) -> models.Deck | None:
        """Visible *and* yours. Editing is never allowed on a shared deck."""
        row = await self._visible_row(deck_id, user_id)
        owner = _owner_uuid(user_id)
        return row if row is not None and owner is not None and row.owner_id == owner else None

    async def get_selection(self, deck_id: str, user_id: str) -> list[SourceSelection] | None:
        row = await self._owned_row(deck_id, user_id)
        if row is None or row.kind is not DeckKind.custom:
            return None
        return await self._decks.get_selection(row)

    async def get_custom_lessons(self, deck_id: str, user_id: str) -> list[CustomLesson]:
        """A custom deck's own lessons with their kanji and words, for the builder."""
        row = await self._owned_row(deck_id, user_id)
        if row is None or row.kind is not DeckKind.custom:
            return []
        return await self._decks.get_custom_lessons(row)

    # -- custom decks ----------------------------------------------------
    async def create_custom(
        self,
        owner_id: str,
        *,
        title: str,
        sources: list[SourceSelection],
        lessons: list[CustomLesson] | None = None,
    ) -> Deck:
        """A custom deck taking these sections and words from these sources.

        ``lessons`` divides it into lessons of its own (``_apply_lessons``).
        """
        owner = await self._check_quota(owner_id)
        cleaned = _clean_lessons(lessons)
        rows = await self._source_rows(sources, owner_id)
        deck = await self._decks.create_custom(
            owner_id=owner, title=_clean_title(title), sources=rows
        )
        loaded = await self._apply_selection(deck, list(zip(rows, sources)))
        return await self._apply_lessons(deck, cleaned, loaded)

    async def update_custom(
        self,
        deck_id: str,
        owner_id: str,
        *,
        title: str | None = None,
        sources: list[SourceSelection] | None = None,
        lessons: list[CustomLesson] | None = None,
    ) -> Deck:
        """Rename it, replace its sources and what it takes from each, or its lessons.

        Each part left out (``None``) is kept as it is.
        """
        row = await self._owned_row(deck_id, owner_id)
        if row is None or row.kind is not DeckKind.custom:
            raise DeckCatalogError("That deck was not found.")
        cleaned = _clean_lessons(lessons)
        if title is not None:
            row.title = _clean_title(title)

        if sources is None:
            # Kept: the selection stays, as long as a source is left.
            current = await self._decks.sources_of(row)
            if not current:
                raise DeckCatalogError("The decks this was built from no longer exist.")
            loaded = await self._decks.load(row)
        else:
            rows = await self._source_rows(sources, owner_id, deck=row)
            await self._decks.set_sources(row, rows)
            loaded = await self._apply_selection(row, list(zip(rows, sources)))
        return await self._apply_lessons(row, cleaned, loaded)

    async def _apply_lessons(
        self, deck: models.Deck, lessons: list[CustomLesson] | None, loaded: Deck
    ) -> Deck:
        """Store a custom deck's own lessons, unless they were left out.

        Lessons are matched by key, so one keeps its key (and the homework set
        on it) however it is renamed or moved; a key the deck has no lesson
        with, such as one the builder made up, makes a new lesson. What is in
        each is checked against the deck as now built: a kanji or word it does
        not have is left out. No lessons at all puts the deck back in one piece.
        """
        if lessons is None:
            return loaded
        await self._decks.set_custom_lessons(deck, lessons, loaded=loaded)
        return await self._decks.load(deck)

    async def _source_rows(
        self, sources: list[SourceSelection], owner_id: str, *, deck: models.Deck | None = None
    ) -> list[models.Deck]:
        """The source decks, checked: visible to the owner, owning their content.

        A custom deck is never accepted as a source — that is what keeps every
        custom deck one level from its content, so references cannot loop.
        (The database refuses it too, with a trigger.)
        """
        if not sources:
            raise DeckCatalogError("Choose at least one deck to build from.")
        if len(sources) > MAX_SOURCES:
            raise DeckCatalogError(f"A deck can be built from at most {MAX_SOURCES} decks.")
        rows: list[models.Deck] = []
        seen: set[uuid.UUID] = set()
        for source in sources:
            row = await self._visible_row(source.deck_id, owner_id)
            if row is None or row.kind not in CONTENT_KINDS or (deck is not None and row.id == deck.id):
                raise DeckCatalogError("That deck was not found.")
            if row.id in seen:
                raise DeckCatalogError(f"{row.title} is listed twice.")
            seen.add(row.id)
            rows.append(row)
        return rows

    async def create_personal(self, user_id: str, title: str) -> uuid.UUID:
        owner = await self._check_quota(user_id)
        return (await self._decks.create_personal(uuid.uuid4(), _clean_title(title), owner)).id

    async def rename(self, deck_id: str, user_id: str, title: str) -> None:
        row = await self._editable_row(deck_id, user_id)
        row.title = _clean_title(title)

    async def deck_usage(self, deck_id: str, owner_id: str) -> DeckUsage:
        """What deleting one of the caller's decks would affect."""
        row = await self._owned_row(deck_id, owner_id)
        if row is None:
            raise DeckCatalogError("That deck was not found.")
        return await self._decks.usage(row)

    async def delete_deck(self, deck_id: str, owner_id: str) -> None:
        """Delete a deck the caller owns. The shared library is not deletable here."""
        row = await self._owned_row(deck_id, owner_id)
        if row is None:
            raise DeckCatalogError("That deck was not found.")
        await self._decks.delete(row)

    async def _apply_selection(
        self, deck: models.Deck, picks: list[tuple[models.Deck, SourceSelection]]
    ) -> Deck:
        """Store what the deck takes from each source, each checked against it."""
        entry_ids: list[int] = []
        vocab_ids: list[uuid.UUID] = []
        for source, pick in picks:
            # Dedupe while keeping the order the learner picked things in.
            kanji = list(dict.fromkeys(pick.kanji))
            words = list(dict.fromkeys(pick.vocab_ids))

            sections = await self._decks.sections_in_deck(source, kanji)
            unknown = [value or "かな" for value in kanji if value not in sections]
            if unknown:
                raise DeckCatalogError(
                    f"These kanji are not in {source.title}: {', '.join(unknown)}"
                )
            known_vocab = await self._decks.vocab_ids_in_deck(source, words)
            if len(known_vocab) != len(words):
                missing = len(words) - len(known_vocab)
                raise DeckCatalogError(f"{missing} selected word(s) are not in {source.title}.")

            entry_ids.extend(sections[value] for value in kanji)
            vocab_ids.extend(known_vocab)

        await self._decks.set_selection(deck, entry_ids=entry_ids, vocab_ids=vocab_ids)

        loaded = await self._decks.load(deck)
        if not loaded.vocab:
            raise DeckCatalogError("Pick at least one kanji or word to put in the deck.")
        return loaded

    # -- import / export -------------------------------------------------
    async def import_document(
        self,
        raw: object,
        *,
        slug: str,
        title: str | None = None,
        owner_id: str,
        choices: list[KanjiChoiceInput] | None = None,
        lessons: list[dict] | None = None,
    ) -> Deck:
        """Import a JSON deck document as the owner's personal deck.

        ``choices`` takes KanjiBase's data for kanji the library also teaches.
        The library is matched again here, so only the server's own data is
        ever taken. ``lessons``, from the import page, lists the lessons the
        document's entries refer to by key; a file names them instead.
        """
        try:
            parsed = parse_deck_document(raw, slug=slug, title=title, lessons=lessons)
        except DeckDocumentError as exc:
            raise DeckCatalogError(str(exc)) from exc
        if choices:
            matches, _ = await self.match_library(parsed)
            apply_choices(parsed, matches, choices)
        return await self.import_parsed(parsed, owner_id=owner_id)

    async def match_library(self, parsed: ParsedDeck) -> tuple[list[KanjiMatch], int]:
        """The document's kanji the library also teaches, and how they compare."""
        return await match_library(
            self._decks, parsed, language=get_settings().library_primary_language
        )

    async def lookup_kanji(self, characters: list[str], words: list[str]) -> list[KanjiMatch]:
        """What the library has for kanji typed into an editor.

        ``words`` are the words already in the deck (as written in it, with
        furigana), so KanjiBase's words it already has are not offered again.
        """
        entries = [ParsedKanji(character=c) for c in dict.fromkeys(characters) if is_kanji_character(c)]
        if not entries:
            return []
        known = []
        for tango in words:
            segments = parse_tango(tango)
            known.append(
                ParsedVocab(
                    tango_raw=tango,
                    surface=surface_of(segments),
                    reading=reading_of(segments),
                    imi="-",
                    segments=[],
                )
            )
        parsed = ParsedDeck(
            slug="lookup",
            title="lookup",
            entries=[*entries, ParsedKanji(character=KANA_SECTION, kana=True, vocab=known)],
        )
        matches, _ = await self.match_library(parsed)
        return matches

    async def import_parsed(self, parsed: ParsedDeck, *, owner_id: str) -> Deck:
        owner = await self._check_quota(owner_id)
        # A reading given for a run of kanji at once is split over them, as a deck from
        # Anki or a file often has it; the editor keeps what the learner writes.
        split_deck(parsed, furigana_split.reference())
        row = await self._decks.write_deck_content(
            parsed, owner_id=owner, primary_language=get_settings().library_primary_language
        )
        logger.info(
            "Imported personal deck %s (%s): %d kanji, %d words",
            parsed.slug,
            owner,
            len(parsed.entries),
            parsed.vocab_count,
        )
        return await self._decks.load(row)

    # -- the deck editor ----------------------------------------------------
    async def editor_document(self, deck_id: str, user_id: str) -> EditorDocument:
        """One of the user's own decks, as the deck editor edits it.

        The document has the import's shape, plus each word's ``id`` (so an
        edit updates that row) and, per kanji, whether the deck keeps its own
        readings and meaning or follows KanjiBase's. Its kanji are matched
        against the library, as an import's are, to show what KanjiBase has.
        """
        row = await self._editable_row(deck_id, user_id)
        language = get_settings().library_primary_language
        lessons = [{"key": lesson.key, "name": lesson.name} for lesson in await self._decks.lesson_rows(row)]
        document: list[dict] = []
        for entry in await self._decks.editor_rows(row):
            words = [
                {
                    "id": str(word.id),
                    "tango": word.tango_raw,
                    "imi": word.imi,
                    "labels": list(word.labels or []),
                    **({"meanings": dict(word.meanings)} if word.meanings else {}),
                    **({"kb_entity_id": word.kb_entity_id} if word.kb_entity_id else {}),
                    **({"lesson": word.lesson.key} if word.lesson is not None else {}),
                }
                for word in entry.words
            ]
            if not entry.character:
                document.append({"kanji": "", "vocab": words})
                continue
            meanings = dict(entry.meanings or {})
            document.append(
                {
                    "kanji": entry.character,
                    "onyomi": list(entry.onyomi or []),
                    "kunyomi": list(entry.kunyomi or []),
                    "imi": meanings.get(language) or next(iter(meanings.values()), ""),
                    **({"meanings": meanings} if meanings else {}),
                    # Nothing of its own: the deck shows (and follows) KanjiBase's.
                    "kanjibase_readings": entry.kunyomi is None and entry.onyomi is None,
                    "kanjibase_meaning": entry.meanings is None,
                    **({"lesson": entry.lesson} if entry.lesson else {}),
                    "vocab": words,
                }
            )
        matches, unchanged = ([], 0)
        if any(word for entry in document for word in entry["vocab"]):
            matches, unchanged = await self.match_library(
                parse_deck_document(document, slug=row.slug or "deck", title=row.title, lessons=lessons)
            )
        meta = (await self._decks.load(row)).meta
        meta.is_owner = True
        return EditorDocument(meta, document, matches, unchanged, language, lessons)

    async def save_content(
        self,
        deck_id: str,
        user_id: str,
        raw: object,
        *,
        title: str | None = None,
        choices: list[KanjiChoiceInput] | None = None,
        lessons: list[dict] | None = None,
        opened_words: list[str] | None = None,
    ) -> tuple[Deck, dict[str, int]]:
        """Save the deck editor's document over one of the user's own decks.

        Rows are updated in place (``DeckRepository.update_deck_content``), so
        words keep their ids. KanjiBase choices work as at import: the library
        is matched again here, and taking readings or a meaning makes the deck
        follow KanjiBase's. ``lessons`` are the deck's lessons as the editor
        left them (``{key, name}``, a new one with a key of the page's own);
        without them the deck keeps none. ``opened_words`` are the ids the
        editor opened with: a word added since is one it never saw, not one it removed.
        """
        row = await self._editable_row(deck_id, user_id)
        try:
            parsed = parse_deck_document(
                raw, slug=row.slug or "deck", title=title or row.title, lessons=lessons or []
            )
        except DeckDocumentError as exc:
            raise DeckCatalogError(str(exc)) from exc
        if choices:
            matches, _ = await self.match_library(parsed)
            apply_choices(parsed, matches, choices)
        if title is not None:
            row.title = _clean_title(title)
        counts = await self._decks.update_deck_content(
            row, parsed, primary_language=get_settings().library_primary_language,
            removable=None if opened_words is None else set(opened_words),
        )
        await self._session.flush()
        deck = await self._decks.load(row)
        deck.is_owner = True
        return deck, counts

    async def add_word(
        self, deck_id: str, user_id: str, word: ParsedVocab, *, new_deck_title: str | None = None
    ) -> uuid.UUID | None:
        """Put one word into one of the user's own decks, leaving the rest as it is.

        A word the deck already has, written and read the same, is not added
        twice. With ``new_deck_title``, a deck that is not there yet is made.
        Returns the new word's id, or ``None`` when it was there already.
        """
        if new_deck_title is not None and await self._decks.resolve(deck_id) is None:
            owner = await self._check_quota(user_id)
            await self._decks.create_personal(uuid.UUID(deck_id), _clean_title(new_deck_title), owner)
        row = await self._editable_row(deck_id, user_id)
        if await self._decks.has_word(row, word.surface, word.reading):
            return None
        return await self._decks.append_word(row, word)

    async def _editable_row(self, deck_id: str, user_id: str) -> models.Deck:
        row = await self._owned_row(deck_id, user_id)
        if row is None:
            raise DeckCatalogError("That deck was not found.")
        if row.kind is not DeckKind.personal:
            raise DeckCatalogError(
                "Only your own imported decks are edited here: a course comes from KanjiBase, "
                "and a deck you built is changed in the deck builder."
            )
        return row

    async def export_document(self, deck_id: str, user_id: str | None) -> list[dict] | None:
        deck = await self.resolve(deck_id, user_id)
        return deck_to_document(deck) if deck else None

    # -- helpers ---------------------------------------------------------
    async def _check_quota(self, owner_id: str) -> uuid.UUID:
        owner = _owner_uuid(owner_id)
        if owner is None:
            raise DeckCatalogError("Not signed in.")
        if await self._decks.count_owned(owner) >= MAX_DECKS_PER_USER:
            raise DeckCatalogError(
                f"You already have {MAX_DECKS_PER_USER} decks. Delete one first."
            )
        return owner


def _clean_lessons(lessons: list[CustomLesson] | None) -> list[CustomLesson] | None:
    """The builder's lessons, checked: named, each key once, not too many."""
    if lessons is None:
        return None
    if len(lessons) > MAX_LESSONS:
        raise DeckCatalogError(f"A deck can have at most {MAX_LESSONS} lessons.")
    cleaned: list[CustomLesson] = []
    keys: set[str] = set()
    for lesson in lessons:
        key = lesson.key.strip()
        name = " ".join(lesson.name.split())[:MAX_LESSON_NAME]
        if not key or not name:
            raise DeckCatalogError("Every lesson needs a name.")
        if key in keys:
            raise DeckCatalogError("A lesson is listed twice.")
        keys.add(key)
        cleaned.append(
            CustomLesson(
                key=key,
                name=name,
                kanji=list(dict.fromkeys(lesson.kanji)),
                vocab_ids=[value.lower() for value in dict.fromkeys(lesson.vocab_ids)],
            )
        )
    return cleaned


def _clean_title(title: str) -> str:
    cleaned = " ".join(title.split())
    if not cleaned:
        raise DeckCatalogError("Give the deck a name.")
    return cleaned[:MAX_TITLE_LENGTH]


def _owner_uuid(user_id: str | None) -> uuid.UUID | None:
    if user_id is None:
        return None
    try:
        return uuid.UUID(user_id)
    except (ValueError, AttributeError, TypeError):
        return None
