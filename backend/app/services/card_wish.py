"""The wanted card: one card each day that practising its words earns.

Each of a learner's local days wants one card they had none of when the day
began: preferably a kanji they have practised already (in a word or by
itself), else the first missing one in course order. Which one is worked out
from the learner and the day, so it stays the same all day without being
stored, and differs from day to day. ``wanted_card_answers`` right answers
that day on words written with it earn it, at ``WANTED_RARITY``, claimed with
the cards practice earns.

A day's wanted card is gone when the day is: nothing carries over and nothing
piles up (PRINCIPLES.md, 9). Only what was claimed is kept (``card_wishes``).
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db import models
from app.models.garden import Rarity
from app.services.card_service import CardError, CardService
from app.services.cards import CardDefinition
from app.services.practice_cards import FULL_CREDIT, TEST_MODE

WANTED_RARITY = Rarity.rare


@dataclass
class Wish:
    day: date
    card: CardDefinition
    #: Right answers today on words written with it, and how many earn it.
    progress: int
    need: int
    claimed: bool
    #: Claiming it brought the user's first copy of it.
    new: bool = False

    @property
    def ready(self) -> bool:
        return not self.claimed and self.progress >= self.need


def local_day(now: datetime, utc_offset_minutes: int) -> date:
    return (now + timedelta(minutes=utc_offset_minutes)).date()


def day_bounds(day: date, utc_offset_minutes: int) -> tuple[datetime, datetime]:
    """When the local day begins and ends, in UTC."""
    start = datetime.combine(day, time.min, tzinfo=timezone.utc) - timedelta(minutes=utc_offset_minutes)
    return start, start + timedelta(days=1)


def pick(candidates: list[CardDefinition], user_id: uuid.UUID, day: date) -> CardDefinition:
    """One of these, the same for the same learner and day."""
    return min(
        candidates,
        key=lambda card: hashlib.sha256(f"{user_id}|{day.isoformat()}|{card.id}".encode()).digest(),
    )


class CardWishes:
    def __init__(self, session: AsyncSession, cards: CardService, settings: Settings) -> None:
        self._session = session
        self._cards = cards
        self._settings = settings

    @property
    def need(self) -> int:
        return max(1, self._settings.wanted_card_answers)

    async def today(self, user_id: str, utc_offset_minutes: int, now: datetime | None = None) -> Wish | None:
        """Today's wanted card, or ``None`` with every card collected."""
        owner = _uuid(user_id)
        day = local_day(now or datetime.now(timezone.utc), utc_offset_minutes)
        start, end = day_bounds(day, utc_offset_minutes)
        claimed = await self._session.get(models.CardWish, (owner, day))
        pool = await self._cards.pool()
        if claimed is not None:
            card = next((card for card in pool if card.id == claimed.card_id), None)
            if card is None:
                return None
            return Wish(day, card, await self._right_answers(owner, card.face, start, end), self.need, True)
        had = await self._owned_before(owner, start)
        missing = [card for card in pool if card.id not in had]
        if not missing:
            return None
        practised = await self._cards.levels(user_id)
        known = [card for card in missing if card.face in practised]
        card = pick(known, owner, day) if known else missing[0]
        return Wish(day, card, await self._right_answers(owner, card.face, start, end), self.need, False)

    async def claim(self, user_id: str, utc_offset_minutes: int, now: datetime | None = None) -> Wish | None:
        """Today's wanted card added to the collection if it is earned and not
        claimed yet; ``None`` otherwise. The caller holds the user's lock."""
        wish = await self.today(user_id, utc_offset_minutes, now)
        if wish is None or not wish.ready:
            return None
        owner = _uuid(user_id)
        wish.new = (await self._cards.card(user_id, wish.card.id)).copies == 0
        await self._cards.add(owner, wish.card.id, WANTED_RARITY)
        self._session.add(models.CardWish(user_id=owner, day=wish.day, card_id=wish.card.id))
        await self._session.flush()
        wish.claimed = True
        return wish

    async def _owned_before(self, user_id: uuid.UUID, moment: datetime) -> set[str]:
        """The cards the user had a copy of before this moment, also any since
        combined into a rarer copy (a row combined down to none is kept)."""
        card = models.UserCard
        rows = await self._session.scalars(
            select(card.card_id).where(card.user_id == user_id, card.first_at < moment).distinct()
        )
        return set(rows)

    async def _right_answers(self, user_id: uuid.UUID, face: str, start: datetime, end: datetime) -> int:
        event = models.AnswerEvent
        return await self._session.scalar(
            select(func.count()).where(
                event.user_id == user_id,
                event.kanji.contains([face]),
                event.answered_at >= start,
                event.answered_at < end,
                event.mode != TEST_MODE,
                event.credit >= FULL_CREDIT,
                ~event.self_graded,
                # A pick between two proves nothing (app.exercises.evidence).
                event.moves_schedule,
            )
        )


def _uuid(user_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(user_id))
    except ValueError as exc:
        raise CardError("Not signed in.") from exc
