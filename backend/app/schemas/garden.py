from __future__ import annotations

import uuid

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
    #: Chests of other kinds given and not opened yet, by chest id.
    owned_chests: dict[str, int] = {}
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
            owned_chests=garden.owned_chests,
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


class CardPublic(BaseModel):
    """A collectible card, and what the user owns of it."""

    #: ``<kind>:<key>``, e.g. ``kanji:一``.
    id: str
    kind: str
    #: What the card shows large: the kanji.
    face: str
    meanings: dict[str, str] = {}
    onyomi: list[str] = []
    kunyomi: list[str] = []
    #: The course it belongs to (the first course teaching the kanji).
    set: str | None = None
    #: Its set, a lesson of that course (``app.services.card_sets``), and the
    #: lesson's name, also per language.
    set_key: str | None = None
    lesson: str | None = None
    lesson_names: dict[str, str] = {}
    #: Still dropping from chests.
    in_pool: bool = True
    #: Copies owned per rarity; only rarities with at least one.
    owned: dict[Rarity, int] = {}
    #: How firmly the user knows the kanji, 0 to 4 (``app.services.memory_levels``).
    level: int = 0
    #: Copies of one rarity that combine into one of the next for this card
    #: (one fewer once the kanji is mastered). Null where it was not worked
    #: out: a card as a chest or practice hands it out.
    combine_need: int | None = None

    @classmethod
    def of_view(cls, view) -> "CardPublic":
        """A card as the collection shows it (``card_service.CardView``)."""
        return cls.of(view.card, view.owned).model_copy(
            update={"level": view.level, "combine_need": view.combine_need}
        )

    @classmethod
    def of(cls, card, owned: dict | None = None) -> "CardPublic":
        return cls(
            id=card.id,
            kind=card.kind,
            face=card.face,
            meanings=card.meanings,
            onyomi=card.onyomi,
            kunyomi=card.kunyomi,
            set=card.set,
            set_key=card.set_key,
            lesson=card.lesson,
            lesson_names=card.lesson_names,
            in_pool=card.in_pool,
            owned=owned or {},
        )


class CardDropPublic(BaseModel):
    card: CardPublic
    rarity: Rarity
    #: The first copy of this card the user has.
    new: bool


class ChestResponse(BaseModel):
    """An opened chest: what it dropped, and the garden with it on the shelf.

    ``plant`` and ``rarity`` are the first garden item, kept for clients from
    before chests could drop several things (and cards); null for a chest
    that drops no item.
    """

    chest: str = "streak"
    plant: Plant | None = None
    rarity: Rarity | None = None
    items: list[Plant] = []
    cards: list[CardDropPublic] = []
    garden: GardenResponse


class ChestTypePublic(BaseModel):
    id: str
    #: Name per language.
    name: dict[str, str]
    #: Opened from the chests a streak earns, rather than bought.
    earned: bool
    #: Bamboo; null for a chest that cannot be bought.
    cost: int | None
    #: How many of each kind come out: ``items``, ``cards``.
    drops: dict[str, int]
    #: The odds per rarity it rolls with.
    drop_rates: dict[Rarity, float]
    #: Given for every finished practice with at least this share of the
    #: points; null for a chest that is not given for practice.
    practice_min_ratio: float | None = None


class ChestListResponse(BaseModel):
    chests: list[ChestTypePublic]
    #: Earned chests waiting to be opened.
    earned: int
    #: Chests of other kinds given and not opened yet, by chest id.
    owned: dict[str, int] = {}
    bamboo: int


class CardSetPublic(BaseModel):
    """One set of cards, a lesson of a course, and how far along it is
    (``app.services.card_sets``)."""

    key: str
    course: str | None = None
    lesson: str | None = None
    lesson_names: dict[str, str] = {}
    total: int
    #: Of its cards: collected, collected at rare or rarer, kanji known for good.
    owned: int
    rare_up: int
    mastered: int
    #: Tiers (``gathered``, ``polished``, ``mastered``) that have paid, and
    #: those reached and waiting to be claimed.
    claimed: list[str] = []
    ready: list[str] = []

    @classmethod
    def of(cls, progress) -> "CardSetPublic":
        return cls(
            key=progress.key, course=progress.course, lesson=progress.lesson,
            lesson_names=progress.lesson_names, total=progress.total, owned=progress.owned,
            rare_up=progress.rare_up, mastered=progress.mastered, claimed=progress.claimed,
            ready=progress.ready(),
        )


class WishPublic(BaseModel):
    """Today's wanted card (``app.services.card_wish``)."""

    card: CardPublic
    #: Right answers today on words written with it, and how many earn it.
    progress: int
    need: int
    claimed: bool
    #: Earned and not claimed yet.
    ready: bool
    rarity: Rarity


class CollectionResponse(BaseModel):
    #: Every card there is to collect (the pool), then any owned card that has
    #: left it.
    cards: list[CardPublic]
    #: Cards in the pool, and how many of them the user has.
    total: int
    collected: int
    #: Copies of one rarity that combine into one of the next.
    combine_count: int
    #: Every rarity, from the most common.
    rarities: list[Rarity] = list(Rarity)
    #: Cards earned by practice and not claimed yet
    #: (``app.services.practice_cards``).
    practice_waiting: int = 0
    #: Right answers on a kanji's words that earn one card of it.
    practice_every: int = 10
    #: Each lesson's set of cards, in course order.
    sets: list[CardSetPublic] = []
    #: Today's wanted card; null with every card collected.
    wanted: WishPublic | None = None
    #: Cards a karuta round takes (``app.services.karuta``): a round needs
    #: at least so many of your own.
    karuta_calls: int = 10


class ClaimedCardPublic(BaseModel):
    """Copies of one card claimed for practice."""

    card: CardPublic
    rarity: Rarity
    count: int
    #: The first copy of this card the user has.
    new: bool
    #: It is the day's wanted card.
    wanted: bool = False


class PracticeClaimResponse(BaseModel):
    #: What was added, in the pool's order; empty when nothing was waiting.
    cards: list[ClaimedCardPublic]


class CombineRequest(BaseModel):
    card_id: str = Field(min_length=3, max_length=64)
    rarity: Rarity


class CombineResponse(BaseModel):
    card: CardPublic
    #: The rarity of the copy that was made.
    made: Rarity


class ClaimedTierPublic(BaseModel):
    """One tier of a set of cards, just paid."""

    set: CardSetPublic
    tier: str
    #: Unopened chests it gave, by chest id (``chests.json``); null for a tier
    #: that only marks the set.
    chest: str | None = None
    count: int = 0


class SetClaimResponse(BaseModel):
    #: What was paid, in course order; empty when nothing was waiting.
    claimed: list[ClaimedTierPublic]


class KarutaFinishRequest(BaseModel):
    """A karuta round played to the end on the device."""

    #: Made on the device for the round; a retry with the same id is paid once.
    round_id: uuid.UUID
    #: The cards taken, one per call (``karuta_calls`` of them).
    taken: list[str] = Field(max_length=50)
    utc_offset_minutes: int = Field(default=0, ge=-14 * 60, le=14 * 60)


class KarutaFinishResponse(BaseModel):
    bamboo: int
    #: Cards taken whose kanji is known for good, each paying a little extra.
    mastered: int
    #: Among the day's paid rounds; later ones are played for fun.
    paid: bool
    rounds_left: int
    balance: int
