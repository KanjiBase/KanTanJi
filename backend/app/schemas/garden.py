from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.garden import Garden, GardenTile, Plant


class ShopResponse(BaseModel):
    plants: list[Plant]


class GardenResponse(BaseModel):
    size: int
    bamboo: int
    tiles: list[GardenTile]

    @classmethod
    def from_garden(cls, garden: Garden, size: int) -> "GardenResponse":
        return cls(size=size, bamboo=garden.bamboo, tiles=garden.tiles)


class PlantRequest(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    plant_id: str
