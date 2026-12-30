from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.deck import Deck, DeckMeta, KanjiEntry, LanguageCoverage, Lesson


class DeckSummary(BaseModel):
    """Deck description as sent to clients (no database ids)."""

    id: str
    title: str
    kanji_count: int
    vocab_count: int
    is_custom: bool
    #: library | personal | custom.
    kind: str
    #: True when the caller owns it; a deck shared with your class is not yours.
    is_owner: bool
    #: Whether the deck builder may open it. The client should ask this rather
    #: than re-deriving it from `kind` and `is_owner` — that re-derivation is
    #: what once put an Edit button on a classmate's shared deck.
    can_edit: bool
    #: True when it owns its own kanji and words, so it can be a source to
    #: build a custom deck out of.
    can_be_source: bool
    #: A custom deck's sources, in order; ``source_deck_id`` is the first.
    source_deck_ids: list[str] = []
    source_deck_id: str | None
    #: Course decks synced from KanjiBase: lesson count and release tag.
    lesson_count: int = 0
    release: str | None = None
    #: Courses: the name per language (``title`` is the primary language's), and
    #: how much of the course has a meaning in each of KanjiBase's languages.
    titles: dict[str, str] = {}
    coverage: list[LanguageCoverage] = []

    @classmethod
    def from_meta(cls, meta: DeckMeta) -> "DeckSummary":
        return cls(
            **meta.model_dump(exclude={"db_id"}),
            can_edit=meta.can_edit,
            can_be_source=meta.kind in ("library", "personal"),
        )


class DeckListResponse(BaseModel):
    decks: list[DeckSummary]


class DeckDetailResponse(DeckSummary):
    entries: list[KanjiEntry]
    #: The course's lessons, in order. Empty for decks that have none.
    lessons: list[Lesson] = []
    #: The languages of the courses its words come from, the primary one first.
    #: Empty when it has none.
    languages: list[str] = []

    @classmethod
    def from_deck(cls, deck: Deck) -> "DeckDetailResponse":
        # Built from the summary rather than from the meta directly, so the
        # computed fields are worked out in exactly one place. Dumping the meta
        # here instead is how `can_edit` went missing from this response.
        return cls(
            **DeckSummary.from_meta(deck.meta).model_dump(),
            entries=deck.entries,
            lessons=deck.lessons,
            languages=deck.languages,
        )


class SourcePick(BaseModel):
    """What a custom deck takes from one source deck."""

    deck_id: str
    #: Kanji whose whole vocabulary goes in; ``""`` is the kana section.
    kanji: list[str] = Field(default=[], max_length=5000)
    #: Individually picked words, by vocab item id.
    vocab_ids: list[str] = Field(default=[], max_length=20000)


class CustomLessonInput(BaseModel):
    """One of a custom deck's own lessons and what the builder put in it."""

    #: An existing lesson's key keeps that lesson; any other key makes a new one.
    key: str = Field(min_length=1, max_length=64)
    name: str = Field(max_length=128)
    #: Its kanji, by character.
    kanji: list[str] = Field(default=[], max_length=5000)
    #: Its words without kanji, by vocab item id.
    vocab_ids: list[str] = Field(default=[], max_length=20000)


class CreateCustomDeckRequest(BaseModel):
    """``sources`` lists every deck it is built from. A client from before a
    deck could have several sends ``source_deck_id``, ``kanji`` and
    ``vocab_ids`` instead, which mean one source."""

    title: str = Field(min_length=1, max_length=64)
    sources: list[SourcePick] | None = None
    source_deck_id: str | None = None
    kanji: list[str] = []
    vocab_ids: list[str] = []
    #: The deck's own lessons, if it is divided into any.
    lessons: list[CustomLessonInput] | None = Field(default=None, max_length=200)

    def picks(self) -> list[SourcePick]:
        if self.sources is not None:
            return self.sources
        if self.source_deck_id is None:
            return []
        return [SourcePick(deck_id=self.source_deck_id, kanji=self.kanji, vocab_ids=self.vocab_ids)]


class UpdateCustomDeckRequest(BaseModel):
    """Every field is optional; omitted ones are left as they are.

    ``sources`` replaces the sources and what is taken from each. The older
    ``kanji`` / ``vocab_ids`` replace the selection from the first source.
    ``lessons`` replaces the deck's own lessons; an empty list removes them.
    """

    title: str | None = Field(default=None, min_length=1, max_length=64)
    sources: list[SourcePick] | None = None
    kanji: list[str] | None = None
    vocab_ids: list[str] | None = None
    lessons: list[CustomLessonInput] | None = Field(default=None, max_length=200)


class CustomDeckResponse(BaseModel):
    """The saved deck, plus the selections that produced it."""

    deck: DeckSummary
    sources: list[SourcePick] = []
    #: Every source's selections together, for clients from before a deck
    #: could have several sources.
    kanji: list[str]
    vocab_ids: list[str]
    #: The deck's own lessons, in order, with what is in each.
    lessons: list[CustomLessonInput] = []


class KanjiChoice(BaseModel):
    """What to take from KanjiBase (the library) for one imported kanji."""

    kanji: str = Field(min_length=1, max_length=8)
    #: KanjiBase's readings instead of the file's.
    readings: bool = False
    #: KanjiBase's meaning instead of the file's.
    meaning: bool = False
    #: KanjiBase's words the file lacks: all (``true``), or these KanjiBase ids.
    words: bool | list[str] = False


class ImportDeckRequest(BaseModel):
    """Import a deck in the project's JSON format, as a deck of one's own."""

    slug: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._-]+$")
    title: str | None = Field(default=None, max_length=128)
    #: Administrators only. Puts the deck in the shared library — visible to
    #: everyone and addressed by ``slug`` — instead of the importer's own
    #: collection. Rejected with 403 for anybody else.
    as_library: bool = False
    entries: list[dict[str, Any]] = Field(
        description="The deck document: a list of {kanji, kunyomi, onyomi, vocab}."
    )
    #: Per kanji the library also teaches, what to take from it. Anything
    #: not listed keeps the file's data. The server matches the library again
    #: itself; this only says which of its matches to apply.
    kanjibase: list[KanjiChoice] = Field(default=[], max_length=5000)
    #: The deck's lessons in order, when the entries refer to them by key (the
    #: import page). Without it, entries name their lessons.
    lessons: list["LessonInput"] | None = Field(default=None, max_length=200)


class LessonInput(BaseModel):
    """A lesson as the editors send it: an existing lesson's key, or one the
    page made up for a new lesson."""

    key: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)


class LessonPublic(BaseModel):
    key: str
    name: str


class ImportPreviewRequest(BaseModel):
    """A deck to read and match against the library, without saving it."""

    format: Literal["json", "csv"]
    #: The CSV text, or a JSON file's text.
    text: str | None = Field(default=None, max_length=2_000_000)
    #: A JSON document already parsed by the client, instead of ``text``.
    entries: list[dict[str, Any]] | None = None


class LibraryKanjiPublic(BaseModel):
    kunyomi: list[str]
    onyomi: list[str]
    meanings: dict[str, str]


class FileKanjiPublic(BaseModel):
    kunyomi: list[str]
    onyomi: list[str]
    #: The file's meaning for the kanji, if it gives one.
    meaning: str = ""


class ExtraWordPublic(BaseModel):
    kb_entity_id: str
    tango: str
    surface: str
    reading: str
    imi: str
    meanings: dict[str, str] = {}
    labels: list[str] = []


class KanjiMatchPublic(BaseModel):
    """An imported kanji the library also teaches, and how the two compare."""

    kanji: str
    #: The library courses that teach it.
    courses: list[str]
    library: LibraryKanjiPublic
    file: FileKanjiPublic
    readings_differ: bool
    meaning_differs: bool
    #: The library's words for it that the file does not have.
    extra_words: list[ExtraWordPublic]


class CsvDeckRequest(BaseModel):
    """A sheet in the original spreadsheet format, exported as CSV."""

    #: The file's text. Roughly 2 MB, far more than any real sheet.
    text: str = Field(min_length=1, max_length=2_000_000)


class CsvIssuePublic(BaseModel):
    #: The spreadsheet row, from 1; 0 for a note about the whole sheet.
    row: int
    #: error (row skipped) | warning (row used, partly) | info.
    severity: str
    message: str


class CsvDeckResponse(BaseModel):
    """The sheet as a deck document, ready for ``POST /decks/import``."""

    entries: list[dict[str, Any]]
    kanji_count: int
    word_count: int
    #: Of those, words written without kanji (the kana section).
    kana_word_count: int = 0
    #: The first problems found; `issue_count` says how many there were.
    issues: list[CsvIssuePublic]
    issue_count: int


class ImportPreviewResponse(CsvDeckResponse):
    """The deck as it would be imported, and its kanji the library also has."""

    #: Every kanji the library also has, in the file's order.
    matches: list[KanjiMatchPublic] = []
    #: How many of them have the same data and no new words.
    unchanged_count: int = 0
    #: The deck as the server read it, in one clean shape (readings as lists,
    #: the kanji's meaning as ``imi`` in ``language``): what the import page
    #: lets the learner edit before importing it.
    document: list[dict[str, Any]] = []
    #: The library's primary language, the one ``imi`` is in.
    language: str = "cs"
    #: The lessons the file's entries name, in order: ``key`` is how the
    #: document refers to each (in a file, its name).
    lessons: list[LessonPublic] = []


class DeckEditorResponse(BaseModel):
    """One of your own decks, opened in the deck editor."""

    deck: DeckSummary
    #: The import's document shape, plus each word's ``id`` and, per kanji,
    #: ``kanjibase_readings`` / ``kanjibase_meaning``: true where the deck keeps
    #: none of its own and follows KanjiBase's.
    document: list[dict[str, Any]]
    #: Its kanji the library (KanjiBase) also has, as for an import.
    matches: list[KanjiMatchPublic] = []
    unchanged_count: int = 0
    language: str = "cs"
    #: The deck's lessons, in order; entries and words without kanji name
    #: theirs by ``key``.
    lessons: list[LessonPublic] = []


class DeckUsageResponse(BaseModel):
    """What deleting one of your decks would affect."""

    #: Classes it is shared with: their students lose it.
    classes: list[str] = []
    #: Your own decks built from it and others: they lose the words taken from it.
    custom_decks: list[str] = []
    #: Your own decks built from it alone: they are deleted with it.
    custom_decks_deleted: list[str] = []
    #: Decks other people (your students) built from it: how many lose its
    #: words, and how many (built from it alone) are deleted with it.
    others_custom_decks: int = 0
    others_custom_decks_deleted: int = 0
    #: Homework practising it: it can no longer be done.
    homework: list[str] = []
    #: Answers recorded on it: kept in the statistics, no longer under this deck.
    answers: int = 0


class LibraryLookupRequest(BaseModel):
    """Kanji typed into an editor, to look up in the library."""

    kanji: list[str] = Field(min_length=1, max_length=50)
    #: The words already in the deck, with furigana, so KanjiBase's words it
    #: has are not offered again.
    words: list[str] = Field(default=[], max_length=20000)


class LibraryLookupResponse(BaseModel):
    #: Those of the kanji the library has; a kanji it lacks is left out.
    matches: list[KanjiMatchPublic] = []


class SaveDeckContentRequest(BaseModel):
    """The deck editor's document, saved over the deck in place."""

    title: str | None = Field(default=None, min_length=1, max_length=128)
    #: Words with an ``id`` update that word; words without one are added.
    #: Sections and words left out are deleted.
    entries: list[dict[str, Any]]
    kanjibase: list[KanjiChoice] = Field(default=[], max_length=5000)
    #: The deck's lessons in order. Entries refer to them by key; a lesson
    #: left out is deleted, and its kanji and words are then in none.
    lessons: list[LessonInput] = Field(default=[], max_length=200)
    #: The ids of the words the editor opened with. Only those can be deleted by
    #: being left out; one added meanwhile, from a phone say, stays.
    opened_words: list[str] | None = None


class SaveDeckContentResponse(BaseModel):
    deck: DeckSummary
    #: Words added, changed and removed.
    added: int
    updated: int
    removed: int
    #: Kanji whose readings, meaning or lesson changed.
    kanji: int = 0


class MergeDecksRequest(BaseModel):
    """Your own imported decks, into the first of them."""

    deck_ids: list[uuid.UUID] = Field(min_length=2, max_length=50)
    title: str = Field(min_length=1, max_length=128)
    #: Their lessons stay, each deck becomes one, or there are none.
    parts: Literal["keep", "decks", "none"] = "keep"


class MergeDecksResponse(BaseModel):
    deck_id: uuid.UUID


class MoveWordsRequest(BaseModel):
    from_deck: uuid.UUID
    word_ids: list[uuid.UUID] = Field(min_length=1, max_length=10_000)
    #: Another own imported deck; without one, a new deck called ``new_title``.
    to_deck: uuid.UUID | None = None
    new_title: str = Field(default="", max_length=128)
    #: A lesson of that deck, by key, for what is new to it.
    lesson: str | None = Field(default=None, max_length=64)
    copy_words: bool = False


class MoveWordsResponse(BaseModel):
    deck_id: uuid.UUID
    moved: int
    #: Words that deck had already: kept once.
    joined: int


class ImportDeckResponse(BaseModel):
    deck: DeckSummary
    imported_kanji: int
    imported_vocab: int
