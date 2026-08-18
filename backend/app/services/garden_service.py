"""Garden minigame: the plant catalogue, the bamboo wallet and the grid itself.

Bamboo is the reward currency: practice exercises call :meth:`award_bamboo`, and
the shop spends it. Keeping both on this service means the quiz side only has to
know that "some reward sink" exists.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path

from app.core.config import Settings
from app.models.garden import Garden, GardenTile, Plant
from app.repositories.json_garden_repository import JsonGardenRepository

logger = logging.getLogger(__name__)


class GardenError(Exception):
    """Raised when a garden action is not allowed."""


class GardenService:
    def __init__(
        self,
        gardens: JsonGardenRepository,
        settings: Settings,
        catalogue_path: Path | None = None,
    ) -> None:
        self._gardens = gardens
        self._settings = settings
        self._catalogue_path = catalogue_path or settings.plants_path
        self._catalogue: dict[str, Plant] | None = None

    # -- catalogue -------------------------------------------------------
    def _ensure_catalogue(self) -> dict[str, Plant]:
        if self._catalogue is None:
            self._catalogue = self._load_catalogue()
        return self._catalogue

    def _load_catalogue(self) -> dict[str, Plant]:
        try:
            raw = json.loads(self._catalogue_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Could not read plant catalogue %s: %s", self._catalogue_path, exc)
            return {}

        catalogue: dict[str, Plant] = {}
        for item in raw:
            try:
                plant = Plant.model_validate(item)
            except ValueError as exc:
                logger.error("Skipping malformed plant entry: %s", exc)
                continue
            catalogue[plant.id] = plant
        logger.info("Loaded %d plant(s) from %s", len(catalogue), self._catalogue_path)
        return catalogue

    def catalogue(self) -> list[Plant]:
        return sorted(self._ensure_catalogue().values(), key=lambda plant: plant.cost)

    def get_plant(self, plant_id: str) -> Plant | None:
        return self._ensure_catalogue().get(plant_id)

    # -- garden ----------------------------------------------------------
    @property
    def size(self) -> int:
        return self._settings.garden_size

    def get_garden(self, user_id: str) -> Garden:
        garden = self._gardens.get(user_id)
        if garden is None:
            # Everyone starts with enough bamboo to plant something right away.
            garden = Garden(user_id=user_id, bamboo=self._settings.garden_starting_bamboo)
            self._gardens.save(garden)
        return garden

    def _validate_coordinates(self, x: int, y: int) -> None:
        if not (0 <= x < self.size and 0 <= y < self.size):
            raise GardenError(f"Tile ({x}, {y}) is outside the {self.size}×{self.size} garden.")

    def _refund_for(self, plant_id: str) -> int:
        plant = self.get_plant(plant_id)
        if plant is None:
            return 0
        return math.floor(plant.cost * self._settings.garden_refund_ratio)

    def plant(self, user_id: str, x: int, y: int, plant_id: str) -> Garden:
        self._validate_coordinates(x, y)
        plant = self.get_plant(plant_id)
        if plant is None:
            raise GardenError(f"'{plant_id}' is not in the shop.")

        garden = self.get_garden(user_id)
        existing = garden.tile_at(x, y)
        if existing is not None and existing.plant_id == plant_id:
            raise GardenError("That plant is already growing on this tile.")

        # Replacing a plant refunds the old one first, so the net cost is the
        # difference rather than the full price.
        refund = self._refund_for(existing.plant_id) if existing else 0
        if garden.bamboo + refund < plant.cost:
            raise GardenError(
                f"Not enough bamboo — {plant.name} costs {plant.cost}, "
                f"you have {garden.bamboo + refund}."
            )

        if existing is not None:
            garden.remove_tile(x, y)
        garden.bamboo += refund - plant.cost
        garden.tiles.append(GardenTile(x=x, y=y, plant_id=plant_id))
        return self._gardens.save(garden)

    def clear(self, user_id: str, x: int, y: int) -> Garden:
        self._validate_coordinates(x, y)
        garden = self.get_garden(user_id)
        removed = garden.remove_tile(x, y)
        if removed is None:
            raise GardenError("There is nothing planted on this tile.")
        garden.bamboo += self._refund_for(removed.plant_id)
        return self._gardens.save(garden)

    # -- rewards ---------------------------------------------------------
    def award_bamboo(self, user_id: str, score: float) -> int:
        """Credit bamboo for a practice score. Returns the amount awarded."""
        amount = math.floor(max(0.0, score) * self._settings.bamboo_per_point)
        if amount <= 0:
            return 0
        garden = self.get_garden(user_id)
        garden.bamboo += amount
        self._gardens.save(garden)
        return amount

    def balance(self, user_id: str) -> int:
        return self.get_garden(user_id).bamboo
