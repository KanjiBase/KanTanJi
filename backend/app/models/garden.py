"""Domain models for the garden minigame."""

from __future__ import annotations

import enum
from datetime import datetime, timezone

from pydantic import BaseModel, Field


class Ground(str, enum.Enum):
    """The surface the scene is laid out on."""

    dirt = "dirt"
    grass = "grass"
    moss = "moss"
    sand = "sand"


class CareStage(str, enum.Enum):
    """How the garden is doing, derived from how recently it was practised.

    ``recovering`` is the state that makes the mechanic fair: once a garden has
    been let go, a single session is not enough to undo it, but the first one
    visibly starts putting things right.
    """

    thriving = "thriving"
    recovering = "recovering"
    wilting = "wilting"
    wilted = "wilted"


class Plant(BaseModel):
    """A catalogue entry in the shop."""

    id: str
    name: str
    name_ja: str
    emoji: str
    cost: int = Field(ge=0)
    category: str = "plants"
    description: str = ""


class GardenItem(BaseModel):
    """One thing placed in the scene.

    ``x`` and ``y`` are fractions of the scene rather than pixels or tiles, so a
    layout looks the same on a phone and on a desktop window.
    """

    id: int
    plant_id: str
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    scale: float = Field(gt=0.0)
    #: Paint order. Higher is nearer the viewer.
    z: int = 0
    planted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    #: Set when the item was placed offline: the id the device knows it by.
    client_id: str | None = None


class GardenCare(BaseModel):
    """The health of the garden, as the client needs to draw it."""

    stage: CareStage
    #: 0 (completely neglected) to 1 (thriving). Drives how drained the colours
    #: are, so the client never has to map stages to numbers itself.
    health: float = Field(ge=0.0, le=1.0)
    #: Hours since the last finished practice session.
    idle_hours: float
    #: Finished sessions still needed to bring the garden back. 0 when well.
    sessions_to_recover: int
    last_practised_at: datetime | None = None


class Garden(BaseModel):
    user_id: str
    bamboo: int = 0
    ground: Ground = Ground.grass
    items: list[GardenItem] = []
    care: GardenCare
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class GardenRules(BaseModel):
    """The garden's numbers, handed to the client.

    A device running the garden offline has to price, refund and age things the
    same way the server will when it replays them. Sending the numbers, rather
    than copying them into the client, means changing a setting here changes
    both sides at once.
    """

    bamboo_per_point: int
    refund_ratio: float
    max_items: int
    min_scale: float
    max_scale: float
    idle_hours: int
    recovery_sessions: int
