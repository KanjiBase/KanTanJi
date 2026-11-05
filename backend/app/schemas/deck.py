from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.models.deck import Deck, DeckMeta, KanjiEntry, Lesson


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
    source_deck_id: str | None
    #: Course decks synced from KanjiBase: lesson count and release tag.
    lesson_count: int = 0
    release: str | None = None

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

    @classmethod
    def from_deck(cls, deck: Deck) -> "DeckDetailResponse":
        # Built from the summary rather than from the meta directly, so the
        # computed fields are worked out in exactly one place. Dumping the meta
        # here instead is how `can_edit` went missing from this response.
        return cls(
            **DeckSummary.from_meta(deck.meta).model_dump(),
            entries=deck.entries,
            lessons=deck.lessons,
        )


class CreateCustomDeckRequest(BaseModel):
    title: str = Field(min_length=1, max_length=64)
    source_deck_id: str
    #: Kanji whose whole vocabulary goes in.
    kanji: list[str] = []
    #: Individually picked words, by vocab item id.
    vocab_ids: list[str] = []


class UpdateCustomDeckRequest(BaseModel):
    """Every field is optional; omitted ones are left as they are."""

    title: str | None = Field(default=None, min_length=1, max_length=64)
    kanji: list[str] | None = None
    vocab_ids: list[str] | None = None


class CustomDeckResponse(BaseModel):
    """The saved deck, plus the selections that produced it."""

    deck: DeckSummary
    kanji: list[str]
    vocab_ids: list[str]


class ImportDeckRequest(BaseModel):
    """Import a deck in the project's JSON format.

    An existing library deck with the same slug is replaced, which makes
    importing an edited export the natural way to update a deck.
    """

    slug: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._-]+$")
    title: str | None = Field(default=None, max_length=128)
    #: Administrators only. Puts the deck in the shared library — visible to
    #: everyone and addressed by ``slug`` — instead of the importer's own
    #: collection. Rejected with 403 for anybody else.
    as_library: bool = False
    entries: list[dict[str, Any]] = Field(
        description="The deck document: a list of {kanji, kunyomi, onyomi, vocab}."
    )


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
    #: The first problems found; `issue_count` says how many there were.
    issues: list[CsvIssuePublic]
    issue_count: int


class ImportDeckResponse(BaseModel):
    deck: DeckSummary
    imported_kanji: int
    imported_vocab: int
