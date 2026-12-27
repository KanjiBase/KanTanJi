"""Opening chests of any kind (``data/chests.json``).

The streak chest is taken from the chests a streak earned. Any other chest is
either taken from the ones the user was given and has not opened (``owned``:
the chest every finished practice gives), or bought with bamboo and opened at
once. What comes out follows the chest's
``drops``: garden items rolled as they always were (a rarity by its odds, then
an item of that rarity) into the inventory, and cards, whose rarity is rolled
by the same odds (any card can come at any rarity) and whose card is any one
of the pool, into the collection. A card is of a kanji the user has learned
(``card_learned_bias`` of the time, by default always): one they have no card
of yet while there is one, else another copy of one they have. Only someone
who has learned nothing gets any kanji. So practice shows in what chests
bring, and karuta, which deals learned cards, has cards to play with. The roll happens on the server only, so a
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
from app.services.memory_levels import LEARNED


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

    async def open(self, user_id: str, chest_id: str | None = None, *, owned: bool = False) -> OpenedChest:
        """Open one chest: the earned one when ``chest_id`` is ``None``.

        ``owned`` opens one the user was given rather than buying one. The
        streak chest is always one earned, so it ignores ``owned``.
        """
        chest = self.earned_type() if chest_id is None else next(
            (item for item in self.types() if item.id == chest_id), None
        )
        if chest is None:
            raise GardenError("There is no such chest.")
        row = await self._garden.require_row(user_id)

        # Everything that can refuse is checked before anything is paid.
        name = chest.name.get("en") or chest.id
        if chest.earned and row.chests <= 0:
            raise GardenError(
                f"No chest to open — practise {self._settings.streak_days} days in a row to earn one."
            )
        take_owned = owned and not chest.earned
        if take_owned and self._gardens.owned_chests(row, chest.id) <= 0:
            raise GardenError(f"You have no {name.lower()} to open.")
        if not chest.earned and not take_owned:
            if chest.cost is None:
                raise GardenError(f"The {name.lower()} cannot be bought: finishing a practice gives one.")
            if row.bamboo < chest.cost:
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
        elif take_owned:
            self._gardens.add_owned_chest(row, chest.id, -1)
        else:
            row.bamboo -= chest.cost or 0

        opened = OpenedChest(chest=chest, items=items)
        for plant in items:
            self._gardens.add_owned(row, plant.id, 1)
            await self._gardens.add_chest_drop(row.user_id, plant, chest=chest.id)
        if pool:
            had = {view.card.id for view in (await self._cards.collection(user_id)).cards if view.copies}
            levels = await self._cards.levels(user_id)
            for _ in range(chest.drops["cards"]):
                card = self._pick_card(pool, had, levels)
                rarity = roll_rarity(rates, self._rng)
                await self._cards.add(row.user_id, card.id, rarity)
                await self._gardens.add_card_drop(row.user_id, card.id, rarity, chest=chest.id)
                opened.cards.append(CardDrop(card, rarity, new=card.id not in had))
                had.add(card.id)
        opened.garden = await self._garden.view(row)
        return opened

    def _pick_card(self, pool: list[CardDefinition], had: set[str], levels: dict[str, int]) -> CardDefinition:
        learned = [card for card in pool if levels.get(card.face, 0) >= LEARNED]
        missing = [card for card in learned if card.id not in had]
        if learned and self._rng.random() < self._settings.card_learned_bias:
            return self._rng.choice(missing or learned)
        return self._rng.choice(pool)
