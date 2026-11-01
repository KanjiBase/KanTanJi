from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from app.models.garden import (
    Garden,
    GardenCare,
    GardenItem,
    GardenRules,
    Ground,
    Plant,
    Rarity,
    StreakDay,
)


class ShopResponse(BaseModel):
    plants: list[Plant]
    #: How the shop and the care mechanic count, for a device that runs them
    #: offline. Optional only so an older client ignoring it stays valid.
    rules: GardenRules | None = None


class GardenResponse(BaseModel):
    bamboo: int
    ground: Ground
    items: list[GardenItem]
    care: GardenCare
    #: Every surface the client may offer, so the picker is not hard-coded there.
    grounds: list[Ground] = list(Ground)
    #: Items owned but not in the scene, by plant id.
    inventory: dict[str, int] = {}
    #: Chests earned and not opened yet.
    chests: int = 0
    #: Recent days with streak practice, oldest first.
    streak_days: list[StreakDay] = []

    @classmethod
    def from_garden(cls, garden: Garden) -> "GardenResponse":
        return cls(
            bamboo=garden.bamboo,
            ground=garden.ground,
            items=garden.items,
            care=garden.care,
            inventory=garden.inventory,
            chests=garden.chests,
            streak_days=garden.streak_days,
        )


class PlaceItemRequest(BaseModel):
    plant_id: str
    #: Scene fractions, not pixels: the layout has to survive any screen size.
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    scale: float | None = Field(default=None, gt=0.0)
    #: Place one from the inventory, for free, rather than buying it.
    from_inventory: bool = False


class UpdateItemRequest(BaseModel):
    """Move, resize or restack. Every field is optional; omitted ones stay put."""

    x: float | None = Field(default=None, ge=0.0, le=1.0)
    y: float | None = Field(default=None, ge=0.0, le=1.0)
    scale: float | None = Field(default=None, gt=0.0)
    bring_to_front: bool = False
    send_to_back: bool = False

    @model_validator(mode="after")
    def reject_both_directions(self) -> "UpdateItemRequest":
        if self.bring_to_front and self.send_to_back:
            raise ValueError("Pick one of bring_to_front or send_to_back, not both.")
        return self


class GroundRequest(BaseModel):
    ground: Ground


class ChestResponse(BaseModel):
    """An opened chest: what it dropped, and the garden with it on the shelf."""

    plant: Plant
    rarity: Rarity
    garden: GardenResponse
