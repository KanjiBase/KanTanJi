from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.models.deck import Deck, DeckMeta, KanjiEntry


class DeckSummary(BaseModel):
    """Deck description as sent to clients (no database ids)."""

    id: str
    title: str
    kanji_count: int
    vocab_count: int
    is_custom: bool
    source_deck_id: str | None

    @classmethod
    def from_meta(cls, meta: DeckMeta) -> "DeckSummary":
        return cls(**meta.model_dump(exclude={"db_id"}))


class DeckListResponse(BaseModel):
    decks: list[DeckSummary]


class DeckDetailResponse(DeckSummary):
    entries: list[KanjiEntry]

    @classmethod
    def from_deck(cls, deck: Deck) -> "DeckDetailResponse":
        return cls(**deck.meta.model_dump(exclude={"db_id"}), entries=deck.entries)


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


class ImportDeckResponse(BaseModel):
    deck: DeckSummary
    imported_kanji: int
    imported_vocab: int
