"""The card collection: every card there is, what you own, and combining."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CardServiceDep, CurrentUserDep, SessionDep
from app.schemas.garden import CardPublic, CollectionResponse, CombineRequest, CombineResponse
from app.services.card_service import CardError

router = APIRouter(prefix="/cards", tags=["cards"])


@router.get("", response_model=CollectionResponse)
async def collection(user: CurrentUserDep, cards: CardServiceDep) -> CollectionResponse:
    """Every card to collect, with how many copies of each you own per rarity."""
    result = await cards.collection(user.id)
    return CollectionResponse(
        cards=[CardPublic.of(view.card, view.owned) for view in result.cards],
        total=result.total,
        collected=result.collected,
        combine_count=result.combine_count,
    )


@router.post("/combine", response_model=CombineResponse)
async def combine(
    payload: CombineRequest, user: CurrentUserDep, cards: CardServiceDep, session: SessionDep
) -> CombineResponse:
    """``combine_count`` copies of a card at one rarity become one copy at the
    next rarity."""
    try:
        view, made = await cards.combine(user.id, payload.card_id, payload.rarity)
    except CardError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await session.commit()
    return CombineResponse(card=CardPublic.of(view.card, view.owned), made=made)
