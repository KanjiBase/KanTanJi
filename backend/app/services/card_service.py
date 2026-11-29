"""The card collection: what a user owns, adding cards, and combining them.

Combining: ``card_combine_count`` copies of one card at one rarity become one
copy of that card at the next rarity (``Rarity`` order). Legendary is the
top, so it cannot be combined further. The count is a setting
(``KANTANJI_CARD_COMBINE_COUNT``), 3 by default.
"""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db import models
from app.models.garden import Rarity
from app.services.cards import CardDefinition, CardSource, card_sources, split_card_id

#: Rarities from the most common up: combining moves one step along.
RARITY_ORDER: list[Rarity] = list(Rarity)


class CardError(Exception):
    """A card action that is not allowed."""


@dataclass
class CardView:
    """One card, and how many copies of it the user has at each rarity."""

    card: CardDefinition
    owned: dict[Rarity, int] = field(default_factory=dict)

    @property
    def copies(self) -> int:
        return sum(self.owned.values())


@dataclass
class Collection:
    cards: list[CardView]
    #: Cards in the pool (what chests drop).
    total: int
    #: Of those, how many the user has at least one copy of.
    collected: int
    combine_count: int


def next_rarity(rarity: Rarity) -> Rarity | None:
    index = RARITY_ORDER.index(rarity)
    return RARITY_ORDER[index + 1] if index + 1 < len(RARITY_ORDER) else None


def roll_rarity(rates: dict[Rarity, float], rng: random.Random) -> Rarity:
    """A rarity by its rate. Every rarity is possible for every card, so unlike
    a garden item's, nothing is left out."""
    weighted = [(rarity, rates.get(rarity, 0.0)) for rarity in RARITY_ORDER if rates.get(rarity, 0.0) > 0]
    if not weighted:
        return RARITY_ORDER[0]
    roll = rng.random() * sum(weight for _, weight in weighted)
    for rarity, weight in weighted:
        if roll < weight:
            return rarity
        roll -= weight
    return weighted[-1][0]


class CardService:
    def __init__(
        self, session: AsyncSession, settings: Settings, sources: list[CardSource] | None = None
    ) -> None:
        self._session = session
        self._settings = settings
        self._sources = sources if sources is not None else card_sources(session)
        self._pool: list[CardDefinition] | None = None

    @property
    def combine_count(self) -> int:
        return max(2, self._settings.card_combine_count)

    async def pool(self) -> list[CardDefinition]:
        """Every card a chest can drop, every source's in turn."""
        if self._pool is None:
            cards: list[CardDefinition] = []
            for source in self._sources:
                cards.extend(await source.pool())
            self._pool = cards
        return self._pool

    async def collection(self, user_id: str) -> Collection:
        """The whole pool, with what the user owns of each, and then any card
        they own that has left the pool since."""
        owned = await self._owned(_uuid(user_id))
        pool = await self.pool()
        views = [CardView(card, owned.pop(card.id, {})) for card in pool]
        collected = sum(1 for view in views if view.copies)
        if owned:
            for card in await self._describe(list(owned)):
                views.append(CardView(card, owned[card.id]))
        return Collection(views, len(pool), collected, self.combine_count)

    async def card(self, user_id: str, card_id: str) -> CardView:
        described = await self._describe([card_id])
        if not described:
            raise CardError("That card was not found.")
        owned = await self._owned(_uuid(user_id), card_id)
        return CardView(described[0], owned.get(card_id, {}))

    async def add(self, user_id: uuid.UUID, card_id: str, rarity: Rarity, count: int = 1) -> None:
        row = await self._session.get(models.UserCard, (user_id, card_id, rarity.value))
        if row is None:
            self._session.add(models.UserCard(user_id=user_id, card_id=card_id, rarity=rarity.value, count=count))
        else:
            row.count += count
        await self._session.flush()

    async def combine(self, user_id: str, card_id: str, rarity: Rarity) -> tuple[CardView, Rarity]:
        """``combine_count`` copies at ``rarity`` → one at the next rarity."""
        target = next_rarity(rarity)
        if target is None:
            raise CardError(f"A {rarity.value} card is already the rarest; it cannot be combined.")
        owner = _uuid(user_id)
        # Locked, so two combines sent at once cannot spend the same copies.
        row = await self._session.scalar(
            select(models.UserCard)
            .where(
                models.UserCard.user_id == owner,
                models.UserCard.card_id == card_id,
                models.UserCard.rarity == rarity.value,
            )
            .with_for_update()
        )
        need = self.combine_count
        have = row.count if row else 0
        if have < need:
            raise CardError(f"Combining takes {need} {rarity.value} copies of this card; you have {have}.")
        row.count -= need
        if row.count == 0:
            await self._session.delete(row)
        await self.add(owner, card_id, target)
        return await self.card(user_id, card_id), target

    async def _owned(self, user_id: uuid.UUID, card_id: str | None = None) -> dict[str, dict[Rarity, int]]:
        stmt = select(models.UserCard).where(models.UserCard.user_id == user_id, models.UserCard.count > 0)
        if card_id is not None:
            stmt = stmt.where(models.UserCard.card_id == card_id)
        out: dict[str, dict[Rarity, int]] = {}
        for row in await self._session.scalars(stmt):
            try:
                rarity = Rarity(row.rarity)
            except ValueError:
                continue
            out.setdefault(row.card_id, {})[rarity] = row.count
        return out

    async def _describe(self, card_ids: list[str]) -> list[CardDefinition]:
        """These cards, from their sources; an id of an unknown kind is left out."""
        by_kind: dict[str, list[str]] = {}
        for card_id in card_ids:
            parts = split_card_id(card_id)
            if parts:
                by_kind.setdefault(parts[0], []).append(parts[1])
        pool = {card.id: card for card in await self.pool()}
        found: list[CardDefinition] = []
        for source in self._sources:
            keys = by_kind.get(source.kind, [])
            missing = [key for key in keys if f"{source.kind}:{key}" not in pool]
            described = await source.describe(missing)
            for key in keys:
                card = pool.get(f"{source.kind}:{key}") or described.get(key)
                if card is not None:
                    found.append(card)
        return found


def _uuid(user_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(user_id))
    except ValueError as exc:
        raise CardError("Not signed in.") from exc
