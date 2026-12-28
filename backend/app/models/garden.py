"""Domain models for the garden minigame."""

from __future__ import annotations

import enum
from datetime import date, datetime, timezone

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


class Rarity(str, enum.Enum):
    """How rarely an item drops from a chest, rarest last.

    Only a chest's odds depend on it: every item is still in the shop at its
    price. The chance of each rarity lives with the prices, in
    ``data/plants.json``.
    """

    common = "common"
    rare = "rare"
    epic = "epic"
    legendary = "legendary"


class Plant(BaseModel):
    """A catalogue entry in the shop."""

    id: str
    name: str
    name_ja: str
    emoji: str
    cost: int = Field(ge=0)
    rarity: Rarity = Rarity.common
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
    #: Placed from the inventory (a chest drop) rather than bought: removing it
    #: puts it back on the shelf instead of refunding bamboo.
    from_inventory: bool = False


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


class StreakDay(BaseModel):
    """The practices finished on one local day that count towards the streak."""

    day: date
    #: Finished without a single mistake.
    perfect: int = 0
    #: Finished at the half-right mark or better, perfect ones included.
    qualifying: int = 0
    #: Flash cards rated.
    cards: int = 0
    #: Bamboo games paid. Counted by the UTC day, which this row is then for.
    game_bamboo: int = 0


class StreakOutcome(BaseModel):
    """What one finished practice did to the streak."""

    day: date
    #: Whether that day now counts as practised.
    day_complete: bool
    #: True only for the practice that tipped the day over.
    became_complete: bool = False
    #: Chests this practice earned, by completing a run of seven days.
    chests_awarded: int = 0


class CardsOutcome(BaseModel):
    """What one set of flash cards brought."""

    awarded: int
    streak: StreakOutcome | None = None
    #: The id of the practice chest, when this set earned it.
    chest: str | None = None


class Garden(BaseModel):
    user_id: str
    bamboo: int = 0
    ground: Ground = Ground.grass
    items: list[GardenItem] = []
    care: GardenCare
    #: Items owned but not in the scene: chest drops, and those taken back out.
    inventory: dict[str, int] = {}
    #: Chests earned and not opened yet.
    chests: int = 0
    #: Chests of other kinds given and not opened yet, by chest id: the one
    #: given for practice.
    owned_chests: dict[str, int] = {}
    #: Recent days with streak practice, oldest first. The device works out
    #: "today" and the current run from these, in its own time zone.
    streak_days: list[StreakDay] = []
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
    #: The chest: the relative chance of each rarity, read from ``plants.json``.
    drop_rates: dict[Rarity, float] = {}
    #: Days in a row that earn a chest.
    streak_days: int = 7
    #: A day counts with this many practices without a mistake…
    streak_perfect: int = 1
    #: …or this many at ``streak_half_ratio`` or better.
    streak_half_sessions: int = 3
    streak_half_ratio: float = 0.5
    #: Shorter practices do not count towards the streak.
    streak_min_questions: int = 5
    #: Practice pays more for right answers in a row (``practice_payout``)…
    combo_tiers: list[ComboTier] = []
    #: …and takes bamboo for wrong ones, more for several in a row.
    miss_penalty: int = 0
    miss_penalty_step: int = 0
    miss_penalty_max: int = 0
    #: A flash card pays this whatever its rating, for so many cards a day.
    card_bamboo: int = 0
    cards_paid_per_day: int = 0
    #: All games together pay at most this a UTC day (``GardenService.pay_game``).
    game_bamboo_per_day: int = 150
    #: The chest each finished practice gives, so the device can say so
    #: before the practice has synced. ``None`` when no chest is given.
    practice_chest: PracticeChest | None = None


class PracticeChest(BaseModel):
    """The chest given for practice (``data/chests.json``, ``for_practice``):
    one for every practice of at least ``streak_min_questions`` questions with
    at least ``min_ratio`` of the points."""

    id: str
    #: Name per language.
    name: dict[str, str]
    min_ratio: float = 0.0
    #: How many of each kind come out: ``items``, ``cards``.
    drops: dict[str, int] = {}


class ComboTier(BaseModel):
    """From ``at`` right answers in a row, each pays ``multiplier`` × a point."""

    at: int
    multiplier: float


GardenRules.model_rebuild()
