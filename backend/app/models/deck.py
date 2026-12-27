"""Domain models for study decks.

These are the shapes the services and API work with. The repository layer maps
SQLAlchemy rows onto them, so nothing above the repositories deals with ORM
objects, lazy loading or database identifiers.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from app.models.selection import WordSelection
from app.services.kana import is_kanji
from app.services.tag_groups import matches_tags


class RubySegment(BaseModel):
    """One chunk of a word plus its optional furigana reading."""

    text: str
    ruby: str | None = None


class Note(BaseModel):
    """A KanjiBase note on a word or kanji, in one language."""

    label: str = ""
    text: str
    format: str = "plain"
    significance: int = 0


class Example(BaseModel):
    """An example sentence, with its translation in the languages that have one."""

    #: Furigana markup, like ``tango_raw``.
    text: str
    segments: list[RubySegment] = []
    translations: dict[str, str] = {}


class LanguageCoverage(BaseModel):
    """How much of a course has a meaning in one language, in percent."""

    language: str
    percent: float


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
    imi: str = Field(description="Meaning in the library's primary language; empty where a library word has none.")
    meanings: dict[str, str] = Field(
        default_factory=dict,
        description="Meaning per language, e.g. {'cs': ..., 'en': ...}. Empty for decks from JSON files.",
    )
    labels: list[str] = []
    library: bool = Field(
        False,
        description=(
            "Stored in a library deck, whose texts are KanjiBase's: a language it has no meaning in "
            "is a language the word does not exist in. A personal deck's word falls back to ``imi``."
        ),
    )
    kb_entity_id: str | None = Field(
        None,
        description=(
            "The KanjiBase word this one is (its entity id), for a link to it in KanjiBase. "
            "Null for a word not from KanjiBase."
        ),
    )
    lesson: str | None = Field(
        None,
        description=(
            "The word's own lesson key, where it is not its kanji's: a personal deck's words "
            "without kanji each name theirs. Null means the entry's lesson."
        ),
    )
    level: int = Field(
        0,
        description=(
            "Importance in its course: 0 = every kanji in it is already taught, "
            "1 = one comes later in the lesson, 2 = in a later lesson or not in the course."
        ),
    )

    notes: dict[str, list[Note]] = Field(
        default_factory=dict, description="Notes per language: KanjiBase's, or the other fields of an Anki card."
    )
    examples: list[Example] = []
    furigana_auto: bool = Field(
        default=False, description="Its furigana was split over the kanji by a guess, for the learner to confirm."
    )

    def meaning_in(self, language: str | None) -> str:
        """The meaning in ``language`` (``None``: the primary one), or ``""``.

        Shared with ``meaningOf`` on the device: ``data/meaning-fixtures.json``.
        """
        if language and self.library:
            return self.meanings.get(language, "")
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
    #: KanjiBase's tags on the kanji itself (``jlpt:N5``, ``wk:1``, free tags).
    tags: list[str] = []
    notes: dict[str, list[Note]] = {}
    #: Key of the lesson that teaches it, in a deck with lessons.
    lesson: str | None = None
    vocab: list[VocabItem] = []

    def lesson_of(self, item: VocabItem) -> str | None:
        """The lesson a word of this entry is taught in: its own, else the entry's."""
        return item.lesson or self.lesson


class Lesson(BaseModel):
    """A section of a deck: a course's, or one a personal deck was arranged into."""

    key: str
    name: str
    #: A course's lesson: its name per language, where it has one.
    names: dict[str, str] = {}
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
    #: How many lessons (a course's, or a personal deck's own); the release
    #: tag for courses synced from KanjiBase.
    lesson_count: int = 0
    release: str | None = None
    #: Courses: the name per language, and how complete each language is.
    titles: dict[str, str] = {}
    coverage: list[LanguageCoverage] = []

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
    titles: dict[str, str] = {}
    coverage: list[LanguageCoverage] = []
    #: The languages of the course, or of the courses a custom deck is built
    #: from, the primary one first. Empty for a deck of the user's own words only.
    languages: list[str] = []

    @property
    def vocab(self) -> list[VocabItem]:
        return [item for entry in self.entries for item in entry.vocab]

    @property
    def characters(self) -> list[str]:
        """Its kanji in the order they are taught, those without words too."""
        listed = [char for lesson in self.lessons for char in lesson.kanji]
        return list(dict.fromkeys([*listed, *(entry.kanji for entry in self.entries if entry.kanji)]))

    def vocab_in(self, chosen: WordSelection) -> list[VocabItem]:
        """The words in play for a choice.

        The one definition of "which words does this exercise draw from",
        shared by the exercises and by the re-grading of synced sessions —
        and mirrored by ``deckVocab`` in ``frontend/src/offline/generators.ts``.
        """
        lessons, characters, words = (
            set(part) if part else None for part in (chosen.lesson_keys, chosen.characters, chosen.word_ids)
        )
        readable = self._learnt(chosen) if chosen.readable_to else None
        return [
            item
            for entry in self.entries
            if characters is None or entry.kanji in characters
            for item in entry.vocab
            if (lessons is None or entry.lesson_of(item) in lessons)
            and (words is None or item.id in words)
            and (chosen.max_level is None or item.level <= chosen.max_level)
            and (readable is None or all(char in readable for char in item.surface if is_kanji(char)))
            and matches_tags(item.labels, chosen.labels)
        ]

    def _learnt(self, chosen: WordSelection) -> set[str]:
        """The kanji known once ``chosen.readable_to`` is."""
        order = self.characters
        if chosen.readable_to in order:
            return set(order[: order.index(chosen.readable_to) + 1])
        picked = set(chosen.characters or ()) | {
            char for lesson in self.lessons if lesson.key in (chosen.lesson_keys or ()) for char in lesson.kanji
        }
        last = max((place for place, char in enumerate(order) if char in picked), default=len(order) - 1)
        return set(order[: last + 1])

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
            titles=self.titles,
            coverage=self.coverage,
        )
