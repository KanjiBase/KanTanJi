"""Garden minigame: the catalogue, the bamboo wallet, the scene and its health.

Bamboo is the reward currency: practice exercises call :meth:`award_bamboo`, and
the shop spends it. Keeping both on this service means the quiz side only has to
know that "some reward sink" exists.

The scene has no grid. Items carry a position, a size and a paint order, all of
which the owner sets, so the service's job is to keep those inside sane bounds
and to charge for what gets placed.
"""

from __future__ import annotations

import logging
import math
import uuid
from datetime import datetime, timezone

from app.core.config import Settings
from app.db import models
from app.models.garden import CareStage, Garden, GardenCare, GardenRules, Ground, Plant
from app.repositories.garden_repository import GardenRepository

logger = logging.getLogger(__name__)


class GardenError(Exception):
    """Raised when a garden action is not allowed."""


class GardenService:
    def __init__(self, gardens: GardenRepository, settings: Settings) -> None:
        self._gardens = gardens
        self._settings = settings

    # -- catalogue -------------------------------------------------------
    async def catalogue(self) -> list[Plant]:
        return await self._gardens.plants()

    async def get_plant(self, plant_id: str) -> Plant | None:
        return await self._gardens.get_plant(plant_id)

    # -- care ------------------------------------------------------------
    def care_for(self, row: models.Garden) -> GardenCare:
        """How the garden is doing, worked out from two stored columns.

        Deliberately a pure function of ``last_practised_at`` and
        ``care_streak``: nothing decays on a timer, and reading the garden never
        writes to it. The stage comes from how long it has been left, and the
        recovery requirement comes from the streak — which is reset to 1 rather
        than incremented whenever a session arrives after a long gap.
        """
        limit = float(self._settings.garden_idle_hours)
        target = self._settings.garden_recovery_sessions
        last = row.last_practised_at

        idle = 0.0 if last is None else max(0.0, _hours_between(last, _now()))
        to_recover = max(0, target - row.care_streak)

        if idle >= limit * 2:
            stage = CareStage.wilted
        elif idle >= limit:
            stage = CareStage.wilting
        elif to_recover > 0:
            stage = CareStage.recovering
        else:
            stage = CareStage.thriving

        return GardenCare(
            stage=stage,
            health=_health(stage, idle, limit, row.care_streak, target),
            idle_hours=round(idle, 1),
            sessions_to_recover=to_recover,
            last_practised_at=last,
        )

    def next_streak(self, last_practised_at: datetime | None, streak: int, now: datetime) -> int:
        """The care streak after one more finished session.

        The whole mechanic turns on this one rule: a session arriving **after a
        long gap starts the streak over** rather than continuing it. That is why
        a neglected garden takes three sessions to come back instead of snapping
        right on the first one.

        Pulled out as a pure function so it can be checked against a table of
        cases without a database or a clock to wind forward.
        """
        target = self._settings.garden_recovery_sessions
        gap = last_practised_at is None or _hours_between(last_practised_at, now) >= float(
            self._settings.garden_idle_hours
        )
        return 1 if gap else min(target, streak + 1)

    async def record_practice(self, user_id: str, at: datetime | None = None) -> None:
        """Note that a practice session was finished — now, or at ``at``.

        ``at`` is for sessions played offline and synced later. Such a session
        can arrive *after* a newer one has already been recorded, and replaying
        it then would move ``last_practised_at`` backwards and make a healthy
        garden look neglected. So an out-of-order session is simply not counted
        towards care: it still earned its bamboo, but the garden only ever
        moves forward in time, which keeps :meth:`next_streak` a plain
        function of "the last session and this one".
        """
        row = await self._require_row(user_id)
        when = at or _now()
        last = row.last_practised_at
        if last is not None and _as_utc(when) < _as_utc(last):
            return
        row.care_streak = self.next_streak(last, row.care_streak, when)
        row.last_practised_at = when
        await self._gardens.flush()

    # -- garden ----------------------------------------------------------
    async def get_garden(self, user_id: str) -> Garden:
        row = await self._require_row(user_id)
        return GardenRepository.to_domain(row, self.care_for(row))

    async def set_ground(self, user_id: str, ground: Ground) -> Garden:
        row = await self._require_row(user_id)
        row.ground = ground.value
        await self._gardens.flush()
        return GardenRepository.to_domain(row, self.care_for(row))

    async def place(
        self,
        user_id: str,
        *,
        plant_id: str,
        x: float,
        y: float,
        scale: float | None = None,
        client_id: uuid.UUID | None = None,
    ) -> Garden:
        plant = await self._gardens.get_plant(plant_id)
        if plant is None:
            raise GardenError(f"'{plant_id}' is not in the shop.")

        row = await self._require_row(user_id)
        if len(row.items) >= self._settings.garden_max_items:
            raise GardenError(
                f"The garden is full — {self._settings.garden_max_items} items is the limit."
            )
        if row.bamboo < plant.cost:
            raise GardenError(
                f"Not enough bamboo — {plant.name} costs {plant.cost}, you have {row.bamboo}."
            )

        row.bamboo -= plant.cost
        await self._gardens.place(
            row,
            plant_id=plant_id,
            x=_clamp(x, 0.0, 1.0),
            y=_clamp(y, 0.0, 1.0),
            scale=self._clamp_scale(scale if scale is not None else 1.0),
            # New things land in front, which is where you just put them.
            z=self._gardens.top_z(row) + 1,
            client_id=client_id,
        )
        return GardenRepository.to_domain(row, self.care_for(row))

    async def update_item(
        self,
        user_id: str,
        item_id: int | uuid.UUID,
        *,
        x: float | None = None,
        y: float | None = None,
        scale: float | None = None,
        bring_to_front: bool = False,
        send_to_back: bool = False,
    ) -> Garden:
        """Move, resize or restack one item. Rearranging is free."""
        row = await self._require_row(user_id)
        item = self._find(row, item_id)
        if item is None:
            raise GardenError("That item is not in your garden.")

        if x is not None:
            item.x = _clamp(x, 0.0, 1.0)
        if y is not None:
            item.y = _clamp(y, 0.0, 1.0)
        if scale is not None:
            item.scale = self._clamp_scale(scale)
        if bring_to_front:
            item.z = self._gardens.top_z(row) + 1
        elif send_to_back:
            item.z = min((other.z for other in row.items), default=0) - 1

        await self._gardens.flush()
        return GardenRepository.to_domain(row, self.care_for(row))

    async def remove_item(self, user_id: str, item_id: int | uuid.UUID) -> Garden:
        row = await self._require_row(user_id)
        item = self._find(row, item_id)
        if item is None:
            raise GardenError("That item is not in your garden.")
        row.bamboo += await self._refund_for(item.plant_id)
        await self._gardens.remove(row, item)
        return GardenRepository.to_domain(row, self.care_for(row))

    async def clear_all(self, user_id: str) -> Garden:
        """Start again. Everything is refunded, so this is never a punishment."""
        row = await self._require_row(user_id)
        for item in list(row.items):
            row.bamboo += await self._refund_for(item.plant_id)
            await self._gardens.remove(row, item)
        return GardenRepository.to_domain(row, self.care_for(row))

    # -- rewards ---------------------------------------------------------
    async def award_bamboo(self, user_id: str, score: float) -> int:
        """Credit bamboo for a practice score. Returns the amount awarded."""
        amount = math.floor(max(0.0, score) * self._settings.bamboo_per_point)
        if amount <= 0:
            return 0
        row = await self._require_row(user_id)
        row.bamboo += amount
        return amount

    async def balance(self, user_id: str) -> int:
        return (await self._require_row(user_id)).bamboo

    def rules(self) -> GardenRules:
        """The numbers a device needs to run the garden while offline."""
        return GardenRules(
            bamboo_per_point=self._settings.bamboo_per_point,
            refund_ratio=self._settings.garden_refund_ratio,
            max_items=self._settings.garden_max_items,
            min_scale=self._settings.garden_min_scale,
            max_scale=self._settings.garden_max_scale,
            idle_hours=self._settings.garden_idle_hours,
            recovery_sessions=self._settings.garden_recovery_sessions,
        )

    # -- helpers ---------------------------------------------------------
    def _find(self, row: models.Garden, item_id: int | uuid.UUID) -> models.GardenItem | None:
        """An item by its server id, or — for one placed offline — its client id."""
        if isinstance(item_id, uuid.UUID):
            return self._gardens.item_by_client_id(row, item_id)
        return self._gardens.item_by_id(row, item_id)

    async def _require_row(self, user_id: str) -> models.Garden:
        row = await self._gardens.get(user_id)
        if row is None:
            # Everyone starts with enough bamboo to place something right away.
            row = await self._gardens.create(
                user_id,
                self._settings.garden_starting_bamboo,
                self._settings.garden_recovery_sessions,
            )
        return row

    async def _refund_for(self, plant_id: str) -> int:
        plant = await self._gardens.get_plant(plant_id)
        if plant is None:
            return 0
        return math.floor(plant.cost * self._settings.garden_refund_ratio)

    def _clamp_scale(self, scale: float) -> float:
        return _clamp(scale, self._settings.garden_min_scale, self._settings.garden_max_scale)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    # Rows written before timezone awareness was enforced can come back naive;
    # treating those as UTC is right and avoids a comparison crash.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _hours_between(start: datetime, end: datetime) -> float:
    return (_as_utc(end) - _as_utc(start)).total_seconds() / 3600.0


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _health(
    stage: CareStage, idle: float, limit: float, streak: int, target: int
) -> float:
    """A single 0–1 number for the client to drive the colour drain with.

    Giving the client one number rather than a stage keeps the mapping from
    "how neglected" to "how drab" on this side, where the thresholds live.
    """
    if stage is CareStage.thriving:
        return 1.0
    if stage is CareStage.recovering:
        # Each session makes a visible difference on the way back.
        return 0.45 + 0.55 * (streak / target if target else 1.0)
    if stage is CareStage.wilting:
        # Fades from 0.75 down to 0.35 across the first idle window.
        return _clamp(0.75 - 0.4 * ((idle - limit) / limit), 0.35, 0.75)
    # Bottoms out rather than going to zero: a dead garden is not motivating.
    return _clamp(0.35 - 0.2 * ((idle - limit * 2) / (limit * 2)), 0.15, 0.35)
