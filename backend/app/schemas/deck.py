from __future__ import annotations

from pydantic import BaseModel

from app.models.deck import DeckMeta, KanjiEntry


class DeckListResponse(BaseModel):
    decks: list[DeckMeta]


class DeckDetailResponse(BaseModel):
    id: str
    title: str
    kanji_count: int
    vocab_count: int
    entries: list[KanjiEntry]
