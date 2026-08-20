from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUserDep, DeckCatalogDep, OptionalUserDep
from app.schemas.deck import (
    CreateCustomDeckRequest,
    CustomDeckResponse,
    DeckDetailResponse,
    DeckListResponse,
    UpdateCustomDeckRequest,
)
from app.services.deck_catalog import DeckCatalogError

router = APIRouter(prefix="/decks", tags=["decks"])


def _not_found(deck_id: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail=f"Deck '{deck_id}' was not found."
    )


@router.get("", response_model=DeckListResponse)
def list_decks(catalog: DeckCatalogDep, user: OptionalUserDep) -> DeckListResponse:
    """Built-in decks, plus the signed-in user's own decks."""
    return DeckListResponse(decks=catalog.list_for(user.id if user else None))


@router.post("/custom", response_model=CustomDeckResponse, status_code=status.HTTP_201_CREATED)
def create_custom_deck(
    payload: CreateCustomDeckRequest, catalog: DeckCatalogDep, user: CurrentUserDep
) -> CustomDeckResponse:
    try:
        deck = catalog.create_custom(
            user.id,
            title=payload.title,
            source_deck_id=payload.source_deck_id,
            kanji=payload.kanji,
            vocab_ids=payload.vocab_ids,
        )
    except DeckCatalogError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    saved = catalog.get_custom(deck.id, user.id)
    return CustomDeckResponse(
        deck=deck.meta,
        kanji=saved.kanji if saved else [],
        vocab_ids=saved.vocab_ids if saved else [],
    )


@router.patch("/custom/{deck_id}", response_model=CustomDeckResponse)
def update_custom_deck(
    deck_id: str,
    payload: UpdateCustomDeckRequest,
    catalog: DeckCatalogDep,
    user: CurrentUserDep,
) -> CustomDeckResponse:
    try:
        deck = catalog.update_custom(
            deck_id,
            user.id,
            title=payload.title,
            kanji=payload.kanji,
            vocab_ids=payload.vocab_ids,
        )
    except DeckCatalogError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    saved = catalog.get_custom(deck.id, user.id)
    return CustomDeckResponse(
        deck=deck.meta,
        kanji=saved.kanji if saved else [],
        vocab_ids=saved.vocab_ids if saved else [],
    )


@router.delete("/custom/{deck_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_custom_deck(deck_id: str, catalog: DeckCatalogDep, user: CurrentUserDep) -> None:
    try:
        catalog.delete_custom(deck_id, user.id)
    except DeckCatalogError as exc:
        raise _not_found(deck_id) from exc


@router.get("/custom/{deck_id}", response_model=CustomDeckResponse)
def get_custom_deck(
    deck_id: str, catalog: DeckCatalogDep, user: CurrentUserDep
) -> CustomDeckResponse:
    """The stored selections, so the builder can reopen a deck for editing."""
    saved = catalog.get_custom(deck_id, user.id)
    deck = catalog.resolve(deck_id, user.id)
    if saved is None or deck is None:
        raise _not_found(deck_id)
    return CustomDeckResponse(deck=deck.meta, kanji=saved.kanji, vocab_ids=saved.vocab_ids)


# Declared last so "/custom/..." is never swallowed by the {deck_id} placeholder.
@router.get("/{deck_id}", response_model=DeckDetailResponse)
def get_deck(deck_id: str, catalog: DeckCatalogDep, user: OptionalUserDep) -> DeckDetailResponse:
    deck = catalog.resolve(deck_id, user.id if user else None)
    if deck is None:
        raise _not_found(deck_id)
    return DeckDetailResponse.from_deck(deck)
