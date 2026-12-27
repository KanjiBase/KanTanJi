"""Sets of cards: the kanji one lesson of a course teaches, collected together.

A set is reached in three tiers, each paying once (``data/card-sets.json``):

* **gathered**: a card of every kanji of the set;
* **polished**: every one of them at rare or rarer;
* **mastered**: every kanji of it known for good (``memory_levels.MASTERED``),
  which needs no card at all: it is about knowing, not collecting.

What a tier paid is remembered in ``card_set_rewards`` (one row per set and
tier), so a tier pays once, even when a card later leaves the set or the set
grows. Only cards still in the pool count; progress is worked out from the
collection whenever it is asked for.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db import models
from app.models.garden import Rarity
from app.repositories.garden_repository import GardenRepository
from app.services.card_service import RARITY_ORDER, CardError, CardService, CardView, Collection
from app.services.chest_catalogue import cached_chests
from app.services.garden_service import GardenService
from app.services.memory_levels import MASTERED

logger = logging.getLogger(__name__)

TIERS = ("gathered", "polished", "mastered")
_RARE_UP = frozenset(RARITY_ORDER[RARITY_ORDER.index(Rarity.rare):])


@dataclass(frozen=True)
class TierReward:
    #: Unopened chests of this kind (``chests.json``), or none.
    chest: str | None = None
    count: int = 0


@dataclass
class SetProgress:
    key: str
    #: The course, and the lesson with its names per language.
    course: str | None
    lesson: str | None
    lesson_names: dict[str, str]
    total: int = 0
    owned: int = 0
    rare_up: int = 0
    mastered: int = 0
    claimed: list[str] = field(default_factory=list)

    def reached(self) -> list[str]:
        done = {
            "gathered": self.owned == self.total,
            "polished": self.rare_up == self.total,
            "mastered": self.mastered == self.total,
        }
        return [tier for tier in TIERS if done[tier]]

    def ready(self) -> list[str]:
        """Reached and not paid yet."""
        return [tier for tier in self.reached() if tier not in self.claimed]


@dataclass
class ClaimedTier:
    progress: SetProgress
    tier: str
    reward: TierReward


def load_rewards(path: Path, chest_ids: set[str]) -> dict[str, TierReward]:
    """Every tier's reward. A tier the file leaves out or gets wrong pays
    nothing but still marks the set (and is logged), so a typo never blocks one."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8")).get("tiers", {})
    except (OSError, json.JSONDecodeError, AttributeError) as exc:
        logger.error("Could not read the card set file %s: %s", path, exc)
        raw = {}
    rewards: dict[str, TierReward] = {}
    for tier in TIERS:
        entry = raw.get(tier) or {}
        chest, count = entry.get("chest"), entry.get("count", 1)
        if chest is None:
            rewards[tier] = TierReward()
        elif chest in chest_ids and isinstance(count, int) and 1 <= count <= 10:
            rewards[tier] = TierReward(chest, count)
        else:
            logger.error("The card set tier '%s' pays an unknown chest or count; it pays nothing.", tier)
            rewards[tier] = TierReward()
    return rewards


def progress_of(collection: Collection, claimed: dict[str, list[str]]) -> list[SetProgress]:
    """Each set of the pool, in the pool's order."""
    sets: dict[str, SetProgress] = {}
    for view in collection.cards:
        card = view.card
        if not card.in_pool or card.set_key is None:
            continue
        progress = sets.get(card.set_key)
        if progress is None:
            progress = sets[card.set_key] = SetProgress(
                card.set_key, card.set, card.lesson, card.lesson_names, claimed=claimed.get(card.set_key, [])
            )
        progress.total += 1
        progress.owned += view.copies > 0
        progress.rare_up += _rare_up(view)
        progress.mastered += view.level >= MASTERED
    return list(sets.values())


def _rare_up(view: CardView) -> bool:
    return any(count > 0 and rarity in _RARE_UP for rarity, count in view.owned.items())


class CardSets:
    def __init__(
        self,
        session: AsyncSession,
        cards: CardService,
        gardens: GardenRepository,
        garden: GardenService,
        settings: Settings,
    ) -> None:
        self._session = session
        self._cards = cards
        self._gardens = gardens
        self._garden = garden
        self._settings = settings

    def rewards(self) -> dict[str, TierReward]:
        chests = {chest.id for chest in cached_chests(self._settings.chests_path) if not chest.earned}
        return load_rewards(self._settings.card_sets_path, chests)

    async def progress(self, user_id: str, collection: Collection) -> list[SetProgress]:
        return progress_of(collection, await self._claimed(_uuid(user_id)))

    async def claim(self, user_id: str) -> list[ClaimedTier]:
        """Every tier reached and not paid yet, paid; nothing when none is."""
        owner = _uuid(user_id)
        # One claim at a time for a user: two sent at once would otherwise
        # both find the same tier unpaid.
        await self._session.execute(select(models.User.id).where(models.User.id == owner).with_for_update())
        collection = await self._cards.collection(user_id)
        rewards = self.rewards()
        claimed: list[ClaimedTier] = []
        garden = None
        for progress in progress_of(collection, await self._claimed(owner)):
            for tier in progress.ready():
                self._session.add(models.CardSetReward(user_id=owner, set_key=progress.key, tier=tier))
                progress.claimed.append(tier)
                reward = rewards[tier]
                if reward.chest:
                    garden = garden or await self._garden.require_row(user_id)
                    self._gardens.add_owned_chest(garden, reward.chest, reward.count)
                claimed.append(ClaimedTier(progress, tier, reward))
        await self._session.flush()
        return claimed

    async def _claimed(self, user_id: uuid.UUID) -> dict[str, list[str]]:
        rows = await self._session.scalars(
            select(models.CardSetReward).where(models.CardSetReward.user_id == user_id)
        )
        out: dict[str, list[str]] = {}
        for row in rows:
            out.setdefault(row.set_key, []).append(row.tier)
        return out


def _uuid(user_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(user_id))
    except ValueError as exc:
        raise CardError("Not signed in.") from exc
