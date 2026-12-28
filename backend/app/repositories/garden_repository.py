"""Garden and plant-catalogue persistence."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import delete, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.util import identity_key
from sqlalchemy.orm import selectinload

from app.db import models
from app.models.garden import (
    Garden,
    GardenCare,
    GardenItem,
    Ground,
    Plant,
    Rarity,
    StreakDay,
)


class GardenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- catalogue -------------------------------------------------------
    async def plants(self) -> list[Plant]:
        stmt = select(models.Plant).order_by(models.Plant.cost, models.Plant.id)
        return [self._to_domain_plant(row) for row in await self._session.scalars(stmt)]

    async def get_plant(self, plant_id: str) -> Plant | None:
        row = await self._session.get(models.Plant, plant_id)
        return self._to_domain_plant(row) if row else None

    @staticmethod
    def _to_domain_plant(row: models.Plant) -> Plant:
        return Plant(
            id=row.id,
            name=row.name,
            name_ja=row.name_ja,
            emoji=row.emoji,
            cost=row.cost,
            rarity=Rarity(row.rarity) if row.rarity in Rarity._value2member_map_ else Rarity.common,
            category=row.category,
            description=row.description,
        )

    async def replace_catalogue(self, plants: list[Plant]) -> int:
        """Upsert the shop catalogue, leaving plants that are still in use alone."""
        existing = {row.id: row for row in await self._session.scalars(select(models.Plant))}
        for plant in plants:
            fields = plant.model_dump(mode="json")
            row = existing.get(plant.id)
            if row is None:
                self._session.add(models.Plant(**fields))
            else:
                for field, value in fields.items():
                    setattr(row, field, value)
        await self._session.flush()
        return len(plants)

    # -- gardens ---------------------------------------------------------
    async def get(self, user_id: str) -> models.Garden | None:
        """The garden, locked until the transaction ends and read afresh: its
        balance is then changed by one request at a time. The account's row is
        locked first, as everything else that locks it does (the schedule, the
        daily counters), so two requests never wait on each other in a circle."""
        try:
            parsed = uuid.UUID(user_id)
        except (ValueError, AttributeError, TypeError):
            return None
        # Loaded already in this transaction, and locked then: the copy here
        # may hold changes not yet written, which reading afresh would lose.
        loaded = self._session.identity_map.get(identity_key(models.Garden, parsed))
        # Expired: a savepoint it was changed in was rolled back, and the lock
        # taken inside it with it; read it again, under a new lock.
        if loaded is not None and not inspect(loaded).expired_attributes:
            return loaded
        await self.lock_owner(parsed)
        stmt = (
            select(models.Garden)
            .where(models.Garden.user_id == parsed)
            .with_for_update(of=models.Garden)
            .execution_options(populate_existing=True)
            .options(
                selectinload(models.Garden.items),
                selectinload(models.Garden.inventory),
                selectinload(models.Garden.owned_chests),
            )
        )
        return await self._session.scalar(stmt)

    async def create(self, user_id: str, bamboo: int, care_streak: int) -> models.Garden:
        # `items=[]` is set while the object is still transient, which marks the
        # collection loaded. Assigning it after the flush would instead trigger
        # a lazy load, and lazy loads are not allowed on an async session.
        garden = models.Garden(
            user_id=uuid.UUID(user_id),
            bamboo=bamboo,
            items=[],
            inventory=[],
            owned_chests=[],
            # A new garden starts healthy with the idle clock running: the care
            # streak begins at the recovery target, so nobody opens the garden
            # for the first time and finds it already needing to be rescued.
            last_practised_at=datetime.now(timezone.utc),
            care_streak=care_streak,
        )
        self._session.add(garden)
        await self._session.flush()
        return garden

    @staticmethod
    def to_domain(
        garden: models.Garden, care: GardenCare, streak_days: list[StreakDay] | None = None
    ) -> Garden:
        return Garden(
            user_id=str(garden.user_id),
            bamboo=garden.bamboo,
            ground=Ground(garden.ground),
            updated_at=garden.updated_at,
            care=care,
            inventory={
                row.plant_id: row.count
                for row in sorted(garden.inventory, key=lambda r: r.plant_id)
                if row.count > 0
            },
            chests=garden.chests,
            owned_chests={
                row.chest_id: row.count
                for row in sorted(garden.owned_chests, key=lambda r: r.chest_id)
                if row.count > 0
            },
            streak_days=streak_days or [],
            items=[
                GardenItem(
                    id=item.id,
                    plant_id=item.plant_id,
                    x=item.x,
                    y=item.y,
                    scale=item.scale,
                    z=item.z,
                    planted_at=item.planted_at,
                    client_id=str(item.client_id) if item.client_id else None,
                    from_inventory=item.from_inventory,
                )
                # Back to front, so the client can paint them in order.
                for item in sorted(garden.items, key=lambda i: (i.z, i.id))
            ],
        )

    def item_by_id(self, garden: models.Garden, item_id: int) -> models.GardenItem | None:
        return next((item for item in garden.items if item.id == item_id), None)

    def item_by_client_id(
        self, garden: models.Garden, client_id: uuid.UUID
    ) -> models.GardenItem | None:
        return next((item for item in garden.items if item.client_id == client_id), None)

    def top_z(self, garden: models.Garden) -> int:
        return max((item.z for item in garden.items), default=0)

    async def place(
        self,
        garden: models.Garden,
        *,
        plant_id: str,
        x: float,
        y: float,
        scale: float,
        z: int,
        client_id: uuid.UUID | None = None,
        from_inventory: bool = False,
    ) -> models.GardenItem:
        item = models.GardenItem(
            user_id=garden.user_id,
            plant_id=plant_id,
            x=x,
            y=y,
            scale=scale,
            z=z,
            client_id=client_id,
            from_inventory=from_inventory,
        )
        garden.items.append(item)
        await self._session.flush()
        return item

    async def remove(self, garden: models.Garden, item: models.GardenItem) -> None:
        garden.items.remove(item)
        await self._session.execute(
            delete(models.GardenItem).where(models.GardenItem.id == item.id)
        )
        await self._session.flush()

    # -- inventory -------------------------------------------------------
    def owned(self, garden: models.Garden, plant_id: str) -> int:
        row = next((r for r in garden.inventory if r.plant_id == plant_id), None)
        return row.count if row else 0

    def add_owned(self, garden: models.Garden, plant_id: str, delta: int) -> None:
        """Change how many of an item are on the shelf. Never below zero."""
        row = next((r for r in garden.inventory if r.plant_id == plant_id), None)
        if row is None:
            row = models.GardenInventory(user_id=garden.user_id, plant_id=plant_id, count=0)
            garden.inventory.append(row)
        row.count = max(0, row.count + delta)

    def owned_chests(self, garden: models.Garden, chest_id: str) -> int:
        row = next((r for r in garden.owned_chests if r.chest_id == chest_id), None)
        return row.count if row else 0

    def add_owned_chest(self, garden: models.Garden, chest_id: str, delta: int) -> None:
        """Change how many unopened chests of one kind someone has. Never below zero."""
        row = next((r for r in garden.owned_chests if r.chest_id == chest_id), None)
        if row is None:
            row = models.OwnedChest(user_id=garden.user_id, chest_id=chest_id, count=0)
            garden.owned_chests.append(row)
        row.count = max(0, row.count + delta)

    async def add_chest_drop(self, user_id: uuid.UUID, plant: Plant, *, chest: str = "streak") -> None:
        self._session.add(
            models.ChestDrop(user_id=user_id, plant_id=plant.id, rarity=plant.rarity.value, chest=chest)
        )
        await self._session.flush()

    async def add_card_drop(self, user_id: uuid.UUID, card_id: str, rarity: Rarity, *, chest: str) -> None:
        self._session.add(models.ChestDrop(user_id=user_id, card_id=card_id, rarity=rarity.value, chest=chest))
        await self._session.flush()

    # -- streak days ------------------------------------------------------
    async def practice_day(self, user_id: uuid.UUID, day: date) -> models.PracticeDay:
        row = await self._session.get(models.PracticeDay, (user_id, day))
        if row is None:
            row = models.PracticeDay(user_id=user_id, day=day, perfect=0, qualifying=0, cards=0, karuta=0)
            self._session.add(row)
        return row

    async def practice_days(
        self, user_id: uuid.UUID, *, limit: int | None = None
    ) -> list[models.PracticeDay]:
        """A learner's practised days, newest first (all of them, or the latest few)."""
        stmt = (
            select(models.PracticeDay)
            .where(models.PracticeDay.user_id == user_id)
            .order_by(models.PracticeDay.day.desc())
        )
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(await self._session.scalars(stmt))

    async def lock_owner(self, user_id: uuid.UUID) -> None:
        """Holds the account's row until the transaction ends: its daily
        counters are then read and raised by one request at a time."""
        await self._session.execute(select(models.User.id).where(models.User.id == user_id).with_for_update())

    async def flush(self) -> None:
        await self._session.flush()
