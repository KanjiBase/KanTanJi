from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import DeckRepositoryDep
from app.schemas.deck import DeckDetailResponse, DeckListResponse

router = APIRouter(prefix="/decks", tags=["decks"])


@router.get("", response_model=DeckListResponse)
def list_decks(decks: DeckRepositoryDep) -> DeckListResponse:
    return DeckListResponse(decks=decks.list_decks())


@router.get("/{deck_id}", response_model=DeckDetailResponse)
def get_deck(deck_id: str, decks: DeckRepositoryDep) -> DeckDetailResponse:
    deck = decks.get_deck(deck_id)
    if deck is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Deck '{deck_id}' was not found."
        )
    meta = deck.meta
    return DeckDetailResponse(
        id=deck.id,
        title=deck.title,
        kanji_count=meta.kanji_count,
        vocab_count=meta.vocab_count,
        entries=deck.entries,
    )
