"""Garden minigame: the plant catalogue, the bamboo wallet and the grid itself.

Bamboo is the reward currency: practice exercises call :meth:`award_bamboo`, and
the shop spends it. Keeping both on this service means the quiz side only has to
know that "some reward sink" exists.
"""

from __future__ import annotations

import logging
import math

from app.core.config import Settings
from app.models.garden import Garden, Plant
from app.repositories.garden_repository import GardenRepository

logger = logging.getLogger(__name__)


class GardenError(Exception):
    """Raised when a garden action is not allowed."""


class GardenService:
    def __init__(self, gardens: GardenRepository, settings: Settings) -> None:
        self._gardens = gardens
        self._settings = settings

    @property
    def size(self) -> int:
        return self._settings.garden_size

    # -- catalogue -------------------------------------------------------
    async def catalogue(self) -> list[Plant]:
        return await self._gardens.plants()

    async def get_plant(self, plant_id: str) -> Plant | None:
        return await self._gardens.get_plant(plant_id)

    # -- garden ----------------------------------------------------------
    async def get_garden(self, user_id: str) -> Garden:
        row = await self._gardens.get(user_id)
        if row is None:
            # Everyone starts with enough bamboo to plant something right away.
            row = await self._gardens.create(user_id, self._settings.garden_starting_bamboo)
        return GardenRepository.to_domain(row)

    def _validate_coordinates(self, x: int, y: int) -> None:
        if not (0 <= x < self.size and 0 <= y < self.size):
            raise GardenError(f"Tile ({x}, {y}) is outside the {self.size}×{self.size} garden.")

    async def _refund_for(self, plant_id: str) -> int:
        plant = await self._gardens.get_plant(plant_id)
        if plant is None:
            return 0
        return math.floor(plant.cost * self._settings.garden_refund_ratio)

    async def plant(self, user_id: str, x: int, y: int, plant_id: str) -> Garden:
        self._validate_coordinates(x, y)
        plant = await self._gardens.get_plant(plant_id)
        if plant is None:
            raise GardenError(f"'{plant_id}' is not in the shop.")

        row = await self._gardens.get(user_id)
        if row is None:
            row = await self._gardens.create(user_id, self._settings.garden_starting_bamboo)

        existing = await self._gardens.tile_at(row, x, y)
        if existing is not None and existing.plant_id == plant_id:
            raise GardenError("That plant is already growing on this tile.")

        # Replacing a plant refunds the old one first, so the net cost is the
        # difference rather than the full price.
        refund = await self._refund_for(existing.plant_id) if existing else 0
        if row.bamboo + refund < plant.cost:
            raise GardenError(
                f"Not enough bamboo — {plant.name} costs {plant.cost}, "
                f"you have {row.bamboo + refund}."
            )

        if existing is not None:
            await self._gardens.remove(row, existing)
        row.bamboo += refund - plant.cost
        await self._gardens.place(row, x, y, plant_id)
        return GardenRepository.to_domain(row)

    async def clear(self, user_id: str, x: int, y: int) -> Garden:
        self._validate_coordinates(x, y)
        row = await self._gardens.get(user_id)
        tile = await self._gardens.tile_at(row, x, y) if row else None
        if row is None or tile is None:
            raise GardenError("There is nothing planted on this tile.")
        row.bamboo += await self._refund_for(tile.plant_id)
        await self._gardens.remove(row, tile)
        return GardenRepository.to_domain(row)

    # -- rewards ---------------------------------------------------------
    async def award_bamboo(self, user_id: str, score: float) -> int:
        """Credit bamboo for a practice score. Returns the amount awarded."""
        amount = math.floor(max(0.0, score) * self._settings.bamboo_per_point)
        if amount <= 0:
            return 0
        row = await self._gardens.get(user_id)
        if row is None:
            row = await self._gardens.create(user_id, self._settings.garden_starting_bamboo)
        row.bamboo += amount
        return amount

    async def balance(self, user_id: str) -> int:
        return (await self.get_garden(user_id)).bamboo
