"""The card collection: every card there is, what you own, combining, the
cards practice earns, sets of cards, and the day's wanted card."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, Response, status

from app.api.conditional import conditional
from app.api.deps import (
    CardServiceDep,
    CardSetsDep,
    CardWishesDep,
    CurrentUserDep,
    KarutaDep,
    PracticeCardsDep,
    SessionDep,
)
from app.schemas.garden import (
    CardPublic,
    CardSetPublic,
    ClaimedCardPublic,
    ClaimedTierPublic,
    CollectionResponse,
    CombineRequest,
    CombineResponse,
    KarutaFinishRequest,
    KarutaFinishResponse,
    PracticeClaimResponse,
    SetClaimResponse,
    WishPublic,
)
from app.services.card_service import CardError
from app.services.card_wish import WANTED_RARITY
from app.services.practice_cards import RARITY

router = APIRouter(prefix="/cards", tags=["cards"])

#: The device's offset from UTC: the wanted card is the learner's day's.
UtcOffset = Annotated[int, Query(ge=-14 * 60, le=14 * 60)]


@router.get("", response_model=CollectionResponse)
async def collection(
    user: CurrentUserDep,
    cards: CardServiceDep,
    practice: PracticeCardsDep,
    sets: CardSetsDep,
    wishes: CardWishesDep,
    karuta: KarutaDep,
    request: Request,
    response: Response,
    utc_offset_minutes: UtcOffset = 0,
) -> CollectionResponse | Response:
    """Every card to collect, with how many copies of each you own per rarity,
    how many cards practice has earned that are not claimed yet, each lesson's
    set, and today's wanted card.

    Carries an ``ETag``: the device keeps a copy to show offline and re-checks
    it on every sync, which costs an empty 304 while nothing has changed.
    """
    result = await cards.collection(user.id)
    waiting = await practice.waiting(user.id)
    wish = await wishes.today(user.id, utc_offset_minutes)
    body = CollectionResponse(
        cards=[CardPublic.of_view(view) for view in result.cards],
        total=result.total,
        collected=result.collected,
        combine_count=result.combine_count,
        practice_waiting=sum(waiting.values()),
        practice_every=practice.every,
        sets=[CardSetPublic.of(progress) for progress in await sets.progress(user.id, result)],
        wanted=WishPublic(
            card=CardPublic.of(wish.card), progress=wish.progress, need=wish.need,
            claimed=wish.claimed, ready=wish.ready, rarity=WANTED_RARITY,
        ) if wish else None,
        karuta_calls=karuta.calls,
    )
    return conditional(body, request, response)


@router.post("/combine", response_model=CombineResponse)
async def combine(
    payload: CombineRequest, user: CurrentUserDep, cards: CardServiceDep, session: SessionDep
) -> CombineResponse:
    """``combine_need`` copies of a card at one rarity become one copy at the
    next rarity."""
    try:
        view, made = await cards.combine(user.id, payload.card_id, payload.rarity)
    except CardError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await session.commit()
    return CombineResponse(card=CardPublic.of_view(view), made=made)


@router.post("/practice/claim", response_model=PracticeClaimResponse)
async def claim_practice_cards(
    user: CurrentUserDep,
    practice: PracticeCardsDep,
    wishes: CardWishesDep,
    session: SessionDep,
    utc_offset_minutes: UtcOffset = 0,
) -> PracticeClaimResponse:
    """Every card practice has earned and not claimed yet, added to the
    collection: a common card of a kanji for every ``practice_every`` right
    answers on its words, and today's wanted card once earned. Nothing waiting
    answers with an empty list."""
    claimed = await practice.claim(user.id)
    wish = await wishes.claim(user.id, utc_offset_minutes)
    await session.commit()
    cards = [
        ClaimedCardPublic(card=CardPublic.of(item.card), rarity=RARITY, count=item.count, new=item.new)
        for item in claimed
    ]
    if wish:
        cards.insert(0, ClaimedCardPublic(
            card=CardPublic.of(wish.card), rarity=WANTED_RARITY, count=1, new=wish.new, wanted=True,
        ))
    return PracticeClaimResponse(cards=cards)


@router.post("/sets/claim", response_model=SetClaimResponse)
async def claim_sets(user: CurrentUserDep, sets: CardSetsDep, session: SessionDep) -> SetClaimResponse:
    """Every tier of every set reached and not paid yet, paid: unopened chests,
    or only the set's stamp. Nothing waiting answers with an empty list."""
    claimed = await sets.claim(user.id)
    await session.commit()
    return SetClaimResponse(
        claimed=[
            ClaimedTierPublic(
                set=CardSetPublic.of(item.progress), tier=item.tier,
                chest=item.reward.chest, count=item.reward.count,
            )
            for item in claimed
        ]
    )


@router.post("/karuta/finish", response_model=KarutaFinishResponse)
async def finish_karuta(
    payload: KarutaFinishRequest, user: CurrentUserDep, karuta: KarutaDep, session: SessionDep
) -> KarutaFinishResponse:
    """A karuta round played to the end: it pays the same however it went,
    a little more for each card of a kanji known for good, for so many rounds
    a day. A retried round answers as the first time and pays nothing more."""
    try:
        outcome = await karuta.finish(user.id, payload.round_id, payload.taken, payload.utc_offset_minutes)
    except CardError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await session.commit()
    return KarutaFinishResponse(**outcome.__dict__)
