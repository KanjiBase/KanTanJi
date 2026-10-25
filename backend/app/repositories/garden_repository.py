"""Garden and plant-catalogue persistence."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import models
from app.models.garden import Garden, GardenCare, GardenItem, Ground, Plant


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
            category=row.category,
            description=row.description,
        )

    async def replace_catalogue(self, plants: list[Plant]) -> int:
        """Upsert the shop catalogue, leaving plants that are still in use alone."""
        existing = {row.id: row for row in await self._session.scalars(select(models.Plant))}
        for plant in plants:
            row = existing.get(plant.id)
            if row is None:
                self._session.add(models.Plant(**plant.model_dump()))
            else:
                for field, value in plant.model_dump().items():
                    setattr(row, field, value)
        await self._session.flush()
        return len(plants)

    # -- gardens ---------------------------------------------------------
    async def get(self, user_id: str) -> models.Garden | None:
        try:
            parsed = uuid.UUID(user_id)
        except (ValueError, AttributeError, TypeError):
            return None
        stmt = (
            select(models.Garden)
            .where(models.Garden.user_id == parsed)
            .options(selectinload(models.Garden.items))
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
    def to_domain(garden: models.Garden, care: GardenCare) -> Garden:
        return Garden(
            user_id=str(garden.user_id),
            bamboo=garden.bamboo,
            ground=Ground(garden.ground),
            updated_at=garden.updated_at,
            care=care,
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
    ) -> models.GardenItem:
        item = models.GardenItem(
            user_id=garden.user_id,
            plant_id=plant_id,
            x=x,
            y=y,
            scale=scale,
            z=z,
            client_id=client_id,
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

    async def flush(self) -> None:
        await self._session.flush()
