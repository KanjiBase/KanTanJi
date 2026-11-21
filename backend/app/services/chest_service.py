"""Opening chests of any kind (``data/chests.json``).

The streak chest is taken from the chests a streak earned; any other chest is
bought with bamboo and opened at once. What comes out follows the chest's
``drops``: garden items rolled as they always were (a rarity by its odds, then
an item of that rarity) into the inventory, and cards, whose rarity is rolled
by the same odds (any card can come at any rarity) and whose card is any one
of the pool, into the collection. The roll happens on the server only, so a
chest needs a connection, and every opening takes a chest or its price, so a
retried request cannot open one twice for free.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from app.core.config import Settings
from app.models.garden import Garden, Plant, Rarity
from app.repositories.garden_repository import GardenRepository
from app.services.card_service import CardService, roll_rarity
from app.services.cards import CardDefinition
from app.services.chest_catalogue import ChestType, cached_chests
from app.services.garden_service import GardenError, GardenService, pick_drop


@dataclass
class CardDrop:
    card: CardDefinition
    rarity: Rarity
    #: The user had no copy of this card at all before.
    new: bool


@dataclass
class OpenedChest:
    chest: ChestType
    items: list[Plant] = field(default_factory=list)
    cards: list[CardDrop] = field(default_factory=list)
    garden: Garden | None = None


class ChestService:
    def __init__(
        self,
        gardens: GardenRepository,
        garden: GardenService,
        cards: CardService,
        settings: Settings,
        rng: random.Random | None = None,
    ) -> None:
        self._gardens = gardens
        self._garden = garden
        self._cards = cards
        self._settings = settings
        self._rng = rng or random.SystemRandom()

    def types(self) -> list[ChestType]:
        return cached_chests(self._settings.chests_path)

    def earned_type(self) -> ChestType:
        return next(chest for chest in self.types() if chest.earned)

    def rates(self, chest: ChestType) -> dict[Rarity, float]:
        return chest.drop_rates or self._garden.drop_rates()

    async def open(self, user_id: str, chest_id: str | None = None) -> OpenedChest:
        """Open one chest: the earned one when ``chest_id`` is ``None``."""
        chest = self.earned_type() if chest_id is None else next(
            (item for item in self.types() if item.id == chest_id), None
        )
        if chest is None:
            raise GardenError("There is no such chest.")
        row = await self._garden.require_row(user_id)

        # Everything that can refuse is checked before anything is paid.
        if chest.earned and row.chests <= 0:
            raise GardenError(
                f"No chest to open — practise {self._settings.streak_days} days in a row to earn one."
            )
        if not chest.earned and row.bamboo < (chest.cost or 0):
            raise GardenError(f"This chest costs {chest.cost} bamboo, and you have {row.bamboo}.")
        rates = self.rates(chest)
        items: list[Plant] = []
        if chest.drops.get("items"):
            plants = await self._gardens.plants()
            for _ in range(chest.drops["items"]):
                plant = pick_drop(plants, rates, self._rng)
                if plant is None:
                    raise GardenError("There is nothing in the shop for a chest to drop.")
                items.append(plant)
        pool = await self._cards.pool() if chest.drops.get("cards") else []
        if chest.drops.get("cards") and not pool:
            raise GardenError("There are no cards to collect yet: the library has no kanji.")

        if chest.earned:
            row.chests -= 1
        else:
            row.bamboo -= chest.cost or 0

        opened = OpenedChest(chest=chest, items=items)
        for plant in items:
            self._gardens.add_owned(row, plant.id, 1)
            await self._gardens.add_chest_drop(row.user_id, plant, chest=chest.id)
        if pool:
            had = {view.card.id for view in (await self._cards.collection(user_id)).cards if view.copies}
            for _ in range(chest.drops["cards"]):
                card = self._rng.choice(pool)
                rarity = roll_rarity(rates, self._rng)
                await self._cards.add(row.user_id, card.id, rarity)
                await self._gardens.add_card_drop(row.user_id, card.id, rarity, chest=chest.id)
                opened.cards.append(CardDrop(card, rarity, new=card.id not in had))
                had.add(card.id)
        opened.garden = await self._garden.view(row)
        return opened
