"""Garden minigame: the catalogue, the bamboo wallet, the scene and its health.

Bamboo is the reward currency: practice exercises call :meth:`award_bamboo`, and
the shop spends it. Keeping both on this service means the quiz side only has to
know that "some reward sink" exists.

The second reward is the **streak chest**: practise on enough days in a row and
a chest is earned (:meth:`record_streak`). The third is the **practice chest**:
every finished practice that counts gives one (:meth:`award_practice_chest`),
which waits unopened. Chests of every kind, earned, given and bought with
bamboo, are opened by ``ChestService``.

The scene has no grid. Items carry a position, a size and a paint order, all of
which the owner sets, so the service's job is to keep those inside sane bounds
and to charge for what gets placed.
"""

from __future__ import annotations

import logging
import math
import random
import uuid
from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone

from app.core.config import Settings
from app.db import models
from app.models.garden import (
    CardsOutcome,
    CareStage,
    ComboTier,
    Garden,
    GardenCare,
    GardenRules,
    Ground,
    Plant,
    PracticeChest,
    Rarity,
    StreakDay,
    StreakOutcome,
)
from app.repositories.garden_repository import GardenRepository
from app.services.chest_catalogue import ChestType, cached_chests, practice_chest
from app.services.garden_catalogue import cached_drop_rates
from app.services.practice_payout import PayoutRules, cards_payout, game_payout

logger = logging.getLogger(__name__)


class GardenError(Exception):
    """Raised when a garden action is not allowed."""


class GardenService:
    def __init__(
        self,
        gardens: GardenRepository,
        settings: Settings,
        rng: random.Random | None = None,
    ) -> None:
        self._gardens = gardens
        self._settings = settings
        #: Rolls the chests. Injected so a test can seed it.
        self._rng = rng or random.SystemRandom()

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
        return await self._view(row)

    async def set_ground(self, user_id: str, ground: Ground) -> Garden:
        row = await self._require_row(user_id)
        row.ground = ground.value
        await self._gardens.flush()
        return await self._view(row)

    async def place(
        self,
        user_id: str,
        *,
        plant_id: str,
        x: float,
        y: float,
        scale: float | None = None,
        client_id: uuid.UUID | None = None,
        from_inventory: bool = False,
    ) -> Garden:
        """Put an item in the scene: bought, or for free from the inventory."""
        plant = await self._gardens.get_plant(plant_id)
        if plant is None:
            raise GardenError(f"'{plant_id}' is not in the shop.")

        row = await self._require_row(user_id)
        if len(row.items) >= self._settings.garden_max_items:
            raise GardenError(
                f"The garden is full — {self._settings.garden_max_items} items is the limit."
            )
        if from_inventory:
            if self._gardens.owned(row, plant_id) <= 0:
                raise GardenError(f"You have no {plant.name} to place — it is not in your items.")
            self._gardens.add_owned(row, plant_id, -1)
        elif row.bamboo < plant.cost:
            raise GardenError(
                f"Not enough bamboo — {plant.name} costs {plant.cost}, you have {row.bamboo}."
            )
        else:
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
            from_inventory=from_inventory,
        )
        return await self._view(row)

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
        return await self._view(row)

    async def remove_item(self, user_id: str, item_id: int | uuid.UUID) -> Garden:
        row = await self._require_row(user_id)
        item = self._find(row, item_id)
        if item is None:
            raise GardenError("That item is not in your garden.")
        await self._take_back(row, item)
        await self._gardens.remove(row, item)
        return await self._view(row)

    async def clear_all(self, user_id: str) -> Garden:
        """Start again. Everything is refunded, so this is never a punishment."""
        row = await self._require_row(user_id)
        for item in list(row.items):
            await self._take_back(row, item)
            await self._gardens.remove(row, item)
        return await self._view(row)

    # -- rewards ---------------------------------------------------------
    async def award_bamboo(self, user_id: str, score: float) -> int:
        """Credit bamboo for a practice score. Returns the amount awarded."""
        amount = math.floor(max(0.0, score) * self._settings.bamboo_per_point)
        if amount <= 0:
            return 0
        row = await self._require_row(user_id)
        row.bamboo += amount
        return amount

    async def apply_bamboo(self, user_id: str, delta: int) -> int:
        """Add a practice's payout, or take back part of what it paid earlier.

        A synced session never pays less than nothing; answering one question
        at a time can take back what that same session already paid, when a
        mistake follows. The balance never goes below zero either way, so
        nobody is ever in debt to the garden. Returns the new balance.
        """
        row = await self._require_row(user_id)
        row.bamboo = max(0, row.bamboo + delta)
        return row.bamboo

    async def spend(self, user_id: str, amount: int) -> int:
        """Take ``amount`` for something bought outside the garden (a game's
        shop), as the garden's own shop does: all of it or, when there is not
        enough, nothing. Returns the new balance. The refusal does not name the
        balance: a game may spend without being allowed to see it."""
        row = await self._require_row(user_id)
        if row.bamboo < amount:
            raise GardenError(f"Not enough bamboo: this costs {amount}.")
        row.bamboo -= amount
        await self._gardens.flush()
        return row.bamboo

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
            drop_rates=self.drop_rates(),
            streak_days=self._settings.streak_days,
            streak_perfect=self._settings.streak_perfect_sessions,
            streak_half_sessions=self._settings.streak_half_sessions,
            streak_half_ratio=self._settings.streak_half_ratio,
            streak_min_questions=self._settings.streak_min_questions,
            combo_tiers=[
                ComboTier(at=at, multiplier=multiplier)
                for at, multiplier in sorted(self._settings.combo_tiers)
            ],
            miss_penalty=self._settings.miss_penalty,
            miss_penalty_step=self._settings.miss_penalty_step,
            miss_penalty_max=self._settings.miss_penalty_max,
            card_bamboo=self._settings.card_bamboo,
            cards_paid_per_day=self._settings.cards_paid_per_day,
            game_bamboo_per_day=self._settings.game_bamboo_per_day,
            practice_chest=self._practice_chest_rule(),
        )

    def payout_rules(self) -> PayoutRules:
        """What practice pays per answer: the combo and the penalties."""
        return PayoutRules(
            per_point=self._settings.bamboo_per_point,
            combo_tiers=tuple(self._settings.combo_tiers),
            miss_penalty=self._settings.miss_penalty,
            miss_penalty_step=self._settings.miss_penalty_step,
            miss_penalty_max=self._settings.miss_penalty_max,
        )

    def drop_rates(self) -> dict[Rarity, float]:
        return cached_drop_rates(self._settings.plants_path)

    # -- streak chests -----------------------------------------------------
    def day_complete(self, perfect: int, qualifying: int) -> bool:
        """Whether a day's practices are enough for it to count."""
        return (
            perfect >= self._settings.streak_perfect_sessions
            or qualifying >= self._settings.streak_half_sessions
        )

    async def record_streak(
        self, user_id: str, *, day: date, score: float, max_score: float
    ) -> StreakOutcome | None:
        """Count one finished practice towards the streak on the learner's ``day``.

        Returns ``None`` for a practice too short to count. Otherwise says
        whether the day is now complete and whether that earned a chest.

        Chests owed are recomputed from every complete day (``chests_from_days``)
        and only the difference is paid. That is what makes a practice synced
        late safe: if it fills in a missing day and joins two runs, the total
        rises by exactly what the joined run is worth, and nothing is ever
        paid twice.
        """
        kind = classify_practice(
            score,
            max_score,
            min_questions=self._settings.streak_min_questions,
            half_ratio=self._settings.streak_half_ratio,
        )
        if kind is None:
            return None
        perfect, qualifying = kind

        garden = await self._require_row(user_id)
        record = await self._gardens.practice_day(garden.user_id, day)
        was_complete = self.day_complete(record.perfect, record.qualifying)
        if perfect:
            record.perfect += 1
        if qualifying:
            record.qualifying += 1
        complete = self.day_complete(record.perfect, record.qualifying)
        await self._gardens.flush()

        awarded = 0
        if complete and not was_complete:
            days = await self._gardens.practice_days(garden.user_id)
            earned = chests_from_days(
                (row.day for row in days if self.day_complete(row.perfect, row.qualifying)),
                self._settings.streak_days,
            )
            if earned > garden.chests_earned:
                awarded = earned - garden.chests_earned
                garden.chests += awarded
                garden.chests_earned = earned
                await self._gardens.flush()

        return StreakOutcome(
            day=day,
            day_complete=complete,
            became_complete=complete and not was_complete,
            chests_awarded=awarded,
        )

    async def record_cards(self, user_id: str, *, day: date, count: int) -> CardsOutcome:
        """Count a set of flash cards on the learner's ``day``.

        The day counts for the streak, and the practice chest is given, once
        ``streak_min_questions`` cards were looked at, in one set or in several:
        stopping early and coming back is as good. Ratings play no part.
        """
        garden = await self._require_row(user_id)
        record = await self._gardens.practice_day(garden.user_id, day)
        before, record.cards = record.cards, record.cards + count
        await self._gardens.flush()
        outcome = CardsOutcome(
            awarded=cards_payout(
                before, count, per_card=self._settings.card_bamboo, paid_per_day=self._settings.cards_paid_per_day
            )
        )
        enough = max(1, self._settings.streak_min_questions)
        if cards_complete_day(before, count, enough):
            outcome.streak = await self.record_streak(user_id, day=day, score=enough, max_score=enough)
            outcome.chest = await self.award_practice_chest(user_id, score=enough, max_score=enough)
        return outcome

    async def lock(self, user_id: str) -> None:
        """Lock the account and its garden, if it has one, until the transaction ends."""
        await self._gardens.get(user_id)

    async def pay_game(self, user_id: str, answers: list[tuple[float, bool]], *, day: date) -> tuple[int, bool]:
        """Pay a game session on the learner's ``day`` (``game_payout``): what it
        paid, and whether today's game bamboo cut it."""
        owner = uuid.UUID(user_id)
        await self._gardens.lock_owner(owner)
        record = await self._gardens.practice_day(owner, day)
        before = record.game_bamboo or 0
        paid, capped = game_payout(
            answers, self.payout_rules(), flat=self._settings.card_bamboo, before=before,
            per_day=self._settings.game_bamboo_per_day,
        )
        record.game_bamboo = before + paid
        await self._gardens.flush()
        if paid:
            await self.apply_bamboo(user_id, paid)
        return paid, capped

    # -- the practice chest ------------------------------------------------
    def practice_chest(self) -> ChestType | None:
        """The chest every finished practice gives (``data/chests.json``), if any."""
        return practice_chest(cached_chests(self._settings.chests_path))

    def _practice_chest_rule(self) -> PracticeChest | None:
        chest = self.practice_chest()
        if chest is None or chest.for_practice is None:
            return None
        return PracticeChest(
            id=chest.id, name=chest.name, min_ratio=chest.for_practice.min_ratio, drops=chest.drops
        )

    async def award_practice_chest(self, user_id: str, *, score: float, max_score: float) -> str | None:
        """Give the practice chest for one finished practice, if it earns one.

        Returns the chest's id, or ``None`` when nothing was given. Called once
        per practice operation: a replayed one is answered from its receipt and
        never gets here, so a practice cannot be paid twice.
        """
        chest = self.practice_chest()
        if chest is None or chest.for_practice is None:
            return None
        if not earns_practice_chest(
            score,
            max_score,
            min_questions=self._settings.streak_min_questions,
            min_ratio=chest.for_practice.min_ratio,
        ):
            return None
        row = await self._require_row(user_id)
        self._gardens.add_owned_chest(row, chest.id, 1)
        await self._gardens.flush()
        return chest.id

    # -- for ChestService --------------------------------------------------
    async def require_row(self, user_id: str) -> models.Garden:
        """The user's garden row, made on first use."""
        return await self._require_row(user_id)

    async def view(self, row: models.Garden) -> Garden:
        return await self._view(row)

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

    async def _view(self, row: models.Garden) -> Garden:
        """The garden as the client sees it, recent streak days included."""
        days = await self._gardens.practice_days(
            row.user_id, limit=self._settings.streak_history_days
        )
        return GardenRepository.to_domain(
            row,
            self.care_for(row),
            [
                StreakDay(
                    day=day.day, perfect=day.perfect, qualifying=day.qualifying, cards=day.cards,
                    game_bamboo=day.game_bamboo,
                )
                for day in reversed(days)
            ],
        )

    async def _take_back(self, row: models.Garden, item: models.GardenItem) -> None:
        """What taking an item out of the scene gives back: the item itself if
        it came from the inventory, part of its price if it was bought."""
        if item.from_inventory:
            self._gardens.add_owned(row, item.plant_id, 1)
        else:
            row.bamboo += await self._refund_for(item.plant_id)

    async def _refund_for(self, plant_id: str) -> int:
        plant = await self._gardens.get_plant(plant_id)
        if plant is None:
            return 0
        return math.floor(plant.cost * self._settings.garden_refund_ratio)

    def _clamp_scale(self, scale: float) -> float:
        return _clamp(scale, self._settings.garden_min_scale, self._settings.garden_max_scale)


def cards_complete_day(before: int, count: int, enough: int) -> bool:
    """Whether these flash cards are the ones that make it ``enough`` for the day."""
    return before < enough <= before + count


def classify_practice(
    score: float, max_score: float, *, min_questions: int, half_ratio: float
) -> tuple[bool, bool] | None:
    """How one finished practice counts towards its day: ``(perfect,
    qualifying)``, or ``None`` when it is too short to count at all.

    Perfect means not one mistake — half credit for a nearly-right reading is
    a mistake. Qualifying means at least ``half_ratio`` of the points, so a
    perfect practice qualifies too. Mirrored on the device in
    ``offline/garden.ts`` and checked against ``data/streak-fixtures.json``.
    """
    if max_score <= 0 or max_score < min_questions:
        return None
    return score >= max_score - 1e-9, score / max_score >= half_ratio - 1e-9


def earns_practice_chest(score: float, max_score: float, *, min_questions: int, min_ratio: float) -> bool:
    """Whether one finished practice earns the practice chest: long enough to
    count towards the streak, and at least ``min_ratio`` of the points. Mirrored
    on the device in ``offline/garden.ts`` and checked against
    ``data/streak-fixtures.json``."""
    if max_score <= 0 or max_score < min_questions:
        return False
    return score / max_score >= min_ratio - 1e-9


def chests_from_days(days: Iterable[date], length: int) -> int:
    """Chests earned by a set of complete days: one per ``length`` days of
    every unbroken run. Seven in a row give one, fourteen two.

    Pure, and it never decreases as days are added — joining two runs only
    ever adds — which is what lets :meth:`GardenService.record_streak` pay the
    difference.
    """
    if length <= 0:
        return 0
    total = 0
    run = 0
    previous: date | None = None
    for day in sorted(set(days)):
        run = run + 1 if previous is not None and day - previous == timedelta(days=1) else 1
        previous = day
        if run % length == 0:
            total += 1
    return total


def pick_drop(
    plants: list[Plant], rates: dict[Rarity, float], rng: random.Random
) -> Plant | None:
    """Roll a rarity by its rate, then one item of that rarity, all equally likely.

    A rarity no item has is left out and the others share its chance, so a
    chest always drops something while the shop has anything at all.
    """
    by_rarity: dict[Rarity, list[Plant]] = {}
    for plant in plants:
        by_rarity.setdefault(plant.rarity, []).append(plant)
    weighted = [
        (rarity, rates.get(rarity, 0.0))
        for rarity in Rarity
        if by_rarity.get(rarity) and rates.get(rarity, 0.0) > 0
    ]
    if not weighted:
        # Every rate is 0 for what the shop holds: fall back to any item.
        pool = [plant for group in by_rarity.values() for plant in group]
        return rng.choice(pool) if pool else None
    roll = rng.random() * sum(weight for _, weight in weighted)
    chosen = weighted[-1][0]
    for rarity, weight in weighted:
        if roll < weight:
            chosen = rarity
            break
        roll -= weight
    group = sorted(by_rarity[chosen], key=lambda plant: plant.id)
    return rng.choice(group)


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
