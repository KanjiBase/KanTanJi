"""Domain models for the garden minigame."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field


class Plant(BaseModel):
    """A catalogue entry in the shop."""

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
