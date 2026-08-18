"""Domain models for the garden minigame."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field


class Plant(BaseModel):
    """A catalogue entry in the shop, loaded from ``data/plants.json``."""

    id: str
    name: str
    name_ja: str
    emoji: str
    cost: int = Field(ge=0)
    category: str = "plants"
    description: str = ""


class GardenTile(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    plant_id: str
    planted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Garden(BaseModel):
    user_id: str
    bamboo: int = 0
    tiles: list[GardenTile] = []
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def tile_at(self, x: int, y: int) -> GardenTile | None:
        return next((tile for tile in self.tiles if tile.x == x and tile.y == y), None)

    def remove_tile(self, x: int, y: int) -> GardenTile | None:
        tile = self.tile_at(x, y)
        if tile is not None:
            self.tiles = [item for item in self.tiles if not (item.x == x and item.y == y)]
        return tile

    def touch(self) -> None:
        self.updated_at = datetime.now(timezone.utc)
