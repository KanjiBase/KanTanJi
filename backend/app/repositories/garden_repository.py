"""Garden and plant-catalogue persistence."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import models
from app.models.garden import Garden, GardenTile, Plant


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
            .options(selectinload(models.Garden.tiles))
        )
        return await self._session.scalar(stmt)

    async def create(self, user_id: str, bamboo: int) -> models.Garden:
        # `tiles=[]` is set while the object is still transient, which marks the
        # collection loaded. Assigning it after the flush would instead trigger
        # a lazy load, and lazy loads are not allowed on an async session.
        garden = models.Garden(user_id=uuid.UUID(user_id), bamboo=bamboo, tiles=[])
        self._session.add(garden)
        await self._session.flush()
        return garden

    @staticmethod
    def to_domain(garden: models.Garden) -> Garden:
        return Garden(
            user_id=str(garden.user_id),
            bamboo=garden.bamboo,
            updated_at=garden.updated_at,
            tiles=[
                GardenTile(x=tile.x, y=tile.y, plant_id=tile.plant_id, planted_at=tile.planted_at)
                for tile in sorted(garden.tiles, key=lambda t: (t.y, t.x))
            ],
        )

    async def tile_at(self, garden: models.Garden, x: int, y: int) -> models.GardenTile | None:
        return next((tile for tile in garden.tiles if tile.x == x and tile.y == y), None)

    async def place(self, garden: models.Garden, x: int, y: int, plant_id: str) -> None:
        garden.tiles.append(models.GardenTile(user_id=garden.user_id, x=x, y=y, plant_id=plant_id))
        await self._session.flush()

    async def remove(self, garden: models.Garden, tile: models.GardenTile) -> None:
        garden.tiles.remove(tile)
        await self._session.execute(
            delete(models.GardenTile).where(models.GardenTile.id == tile.id)
        )
        await self._session.flush()
