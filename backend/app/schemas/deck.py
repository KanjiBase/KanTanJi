from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.deck import Deck, DeckMeta, KanjiEntry


class DeckListResponse(BaseModel):
    decks: list[DeckMeta]


class DeckDetailResponse(BaseModel):
    id: str
    title: str
    kanji_count: int
    vocab_count: int
    is_custom: bool
    source_deck_id: str | None
    entries: list[KanjiEntry]

    @classmethod
    def from_deck(cls, deck: Deck) -> "DeckDetailResponse":
        meta = deck.meta
        return cls(
            id=deck.id,
            title=deck.title,
            kanji_count=meta.kanji_count,
            vocab_count=meta.vocab_count,
            is_custom=deck.is_custom,
            source_deck_id=deck.source_deck_id,
            entries=deck.entries,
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

    deck: DeckMeta
    kanji: list[str]
    vocab_ids: list[str]
