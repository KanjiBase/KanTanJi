"""Domain models for study decks.

These are the shapes the services and API work with. The repository layer maps
SQLAlchemy rows onto them, so nothing above the repositories deals with ORM
objects, lazy loading or database identifiers.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class RubySegment(BaseModel):
    """One chunk of a word plus its optional furigana reading."""

    text: str
    ruby: str | None = None


class VocabItem(BaseModel):
    id: str = Field(description="Public id of the vocabulary row (a UUID).")
    deck_id: str = Field(description="Public id of the deck this word is stored in.")
    kanji: str = Field(
        description="The kanji this vocabulary item belongs to; empty for a word written without kanji."
    )
    tango_raw: str = Field(description="Original markup, e.g. '一<いち>年<ねん>生<せい>'.")
    surface: str = Field(description="The word without furigana markup, e.g. '一年生'.")
    reading: str = Field(description="Full kana reading, e.g. 'いちねんせい'.")
    segments: list[RubySegment]
    imi: str = Field(description="Meaning in the library's primary language.")
    meanings: dict[str, str] = Field(
        default_factory=dict,
        description="Meaning per language, e.g. {'cs': ..., 'en': ...}. Empty for decks from JSON files.",
    )
    labels: list[str] = []
    level: int = Field(
        0,
        description=(
            "Importance in its course: 0 = every kanji in it is already taught, "
            "1 = one comes later in the lesson, 2 = in a later lesson or not in the course."
        ),
    )

    def meaning_in(self, language: str | None) -> str:
        """The meaning in ``language``, falling back to the primary one."""
        return (self.meanings.get(language) if language else None) or self.imi


class KanjiEntry(BaseModel):
    #: The kanji; empty for the kana section.
    kanji: str
    #: The deck's kana section: its words written without kanji. At most one
    #: per deck, always last, and never counted as a kanji.
    kana: bool = False
    kunyomi: list[str] = []
    onyomi: list[str] = []
    meanings: dict[str, str] = {}
    #: Key of the lesson that teaches it, in a course deck.
    lesson: str | None = None
    vocab: list[VocabItem] = []


class Lesson(BaseModel):
    """A section of a course deck."""

    key: str
    name: str
    kanji: list[str] = []


class DeckMeta(BaseModel):
    """Lightweight deck description, used for deck listings."""

    #: Public identifier: the slug for built-in decks, the UUID for custom ones.
    id: str
    #: Database primary key. Never leaves the service layer.
    db_id: uuid.UUID
    title: str
    kanji_count: int
    vocab_count: int
    #: True for anything that is not a shared library deck.
    is_custom: bool = False
    #: Which kind it is: library, personal or custom.
    kind: str = "library"
    #: True when the user who asked owns it. A deck shared with your class is
    #: visible but not yours.
    is_owner: bool = False
    #: For custom decks, the public ids of the decks their selections point
    #: into, in order. ``source_deck_id`` is the first of them, kept for clients
    #: from before a custom deck could have several.
    source_deck_ids: list[str] = []
    source_deck_id: str | None = None
    #: Course decks synced from KanjiBase: how many lessons, and which release.
    lesson_count: int = 0
    release: str | None = None

    @property
    def can_edit(self) -> bool:
        """Whether the deck builder can open it.

        Three things have to line up, and conflating them is what let the UI
        offer an Edit button on a classmate's deck: it must be a *custom*
        selection (personal imports own their rows and have nothing to select),
        and it must be *yours*.
        """
        return self.is_owner and self.kind == "custom"


class Deck(BaseModel):
    id: str
    db_id: uuid.UUID
    title: str
    entries: list[KanjiEntry]
    is_custom: bool = False
    kind: str = "library"
    is_owner: bool = False
    source_deck_ids: list[str] = []
    source_deck_id: str | None = None
    lessons: list[Lesson] = []
    release: str | None = None

    @property
    def vocab(self) -> list[VocabItem]:
        return [item for entry in self.entries for item in entry.vocab]

    def vocab_in(self, lesson_keys: list[str] | None = None, max_level: int | None = None) -> list[VocabItem]:
        """The words in play for a choice of lessons and importance level.

        The one definition of "which words does this exercise draw from",
        shared by the generators and by the re-grading of synced sessions —
        and mirrored by ``deckVocab`` in ``frontend/src/offline/generators.ts``.
        ``None`` means "all lessons" and "every level".
        """
        wanted = set(lesson_keys) if lesson_keys else None
        return [
            item
            for entry in self.entries
            if wanted is None or entry.lesson in wanted
            for item in entry.vocab
            if max_level is None or item.level <= max_level
        ]

    @property
    def meta(self) -> DeckMeta:
        return DeckMeta(
            id=self.id,
            db_id=self.db_id,
            title=self.title,
            kanji_count=sum(1 for entry in self.entries if not entry.kana),
            vocab_count=len(self.vocab),
            is_custom=self.is_custom,
            kind=self.kind,
            is_owner=self.is_owner,
            source_deck_ids=self.source_deck_ids,
            source_deck_id=self.source_deck_id,
            lesson_count=len(self.lessons),
            release=self.release,
        )
