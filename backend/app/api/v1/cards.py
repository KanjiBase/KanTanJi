"""The card collection: every card there is, what you own, and combining."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.api.conditional import conditional
from app.api.deps import CardServiceDep, CurrentUserDep, SessionDep
from app.schemas.garden import CardPublic, CollectionResponse, CombineRequest, CombineResponse
from app.services.card_service import CardError

router = APIRouter(prefix="/cards", tags=["cards"])


@router.get("", response_model=CollectionResponse)
async def collection(
    user: CurrentUserDep, cards: CardServiceDep, request: Request, response: Response
) -> CollectionResponse | Response:
    """Every card to collect, with how many copies of each you own per rarity.

    Carries an ``ETag``: the device keeps a copy to show offline and re-checks
    it on every sync, which costs an empty 304 while nothing has changed.
    """
    result = await cards.collection(user.id)
    body = CollectionResponse(
        cards=[CardPublic.of(view.card, view.owned) for view in result.cards],
        total=result.total,
        collected=result.collected,
        combine_count=result.combine_count,
    )
    return conditional(body, request, response)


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
