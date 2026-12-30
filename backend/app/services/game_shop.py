"""A game's shop: bamboo spent on what its catalogue sells (``game_catalogs``).

The price is the catalogue's; a game says only what it buys, with an id of
its own for the purchase so that sending it again buys nothing more. Bamboo
is taken under the garden's lock (the account's row, then the garden), as
every payment is, so two purchases at once cannot spend it twice; what is
owned is read and written under the same lock.
"""

from __future__ import annotations

import uuid

from app.models.user import User
from app.repositories.game_shop_repository import GameShopRepository
from app.schemas.game import Amount
from app.schemas.game_shop import Purchase, Shop, ShopItem, Used
from app.services.game_catalogs import Catalog, CatalogItem
from app.services.game_service import BAMBOO
from app.services.garden_service import GardenError, GardenService

PURCHASE = "purchase"
USE = "use"


class ShopError(Exception):
    """A request that cannot be done; ``status`` is the HTTP status it means."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


class GameShop:
    def __init__(self, owned: GameShopRepository, garden: GardenService, catalogs: dict[str, Catalog]) -> None:
        self._owned = owned
        self._garden = garden
        self._catalogs = catalogs

    async def shop(self, user: User, app: str, *, language: str | None) -> Shop:
        catalog = self._catalog(app)
        owned = await self._owned.owned(user.id, app)
        return Shop(
            items=[
                ShopItem(
                    id=item.id, name=item.name_in(language), kind=item.kind, price=item.price,
                    requires=list(item.requires), max_stack=item.max_stack, owned=owned.get(item.id, 0),
                )
                for item in catalog.items.values()
            ],
            balances=[Amount(currency=BAMBOO, amount=await self._garden.balance(user.id))],
        )

    async def buy(self, user: User, app: str, item_id: str, purchase_id: uuid.UUID) -> Purchase:
        item = self._item(app, item_id)
        await self._garden.lock(user.id)
        repeated = await self._repeated(user, app, PURCHASE, purchase_id, item_id)
        if repeated is not None:
            return Purchase.model_validate(repeated)

        owned = await self._owned.owned(user.id, app)
        missing = [required for required in item.requires if owned.get(required, 0) < 1]
        if missing:
            raise ShopError(f"Buy {', '.join(missing)} first.", 422)
        have = owned.get(item.id, 0)
        if item.kind == "permanent" and have:
            # Nothing changed, so nothing to remember: sending it again gives the same answer anyway.
            return Purchase(item=item.id, owned=have, spent=0, balances=await self._balances(user))
        if item.kind == "consumable" and have >= item.max_stack:
            raise ShopError(f"You can hold at most {item.max_stack} of these.", 409)
        try:
            balance = await self._garden.spend(user.id, item.price)
        except GardenError as exc:
            raise ShopError(str(exc), 409) from exc
        if item.kind != "instant":
            have += 1
            await self._owned.set_quantity(user.id, app, item.id, have)
        result = Purchase(
            item=item.id, owned=have, spent=item.price, balances=[Amount(currency=BAMBOO, amount=balance)]
        )
        await self._owned.add_receipt(
            user.id, app, PURCHASE, purchase_id, item=item.id, result=result.model_dump(mode="json")
        )
        return result

    async def use(self, user: User, app: str, item_id: str, use_id: uuid.UUID) -> Used:
        item = self._item(app, item_id)
        if item.kind != "consumable":
            raise ShopError("Only what is used up can be used.", 422)
        await self._garden.lock(user.id)
        repeated = await self._repeated(user, app, USE, use_id, item_id)
        if repeated is not None:
            return Used.model_validate(repeated)
        have = (await self._owned.owned(user.id, app)).get(item.id, 0)
        if have < 1:
            raise ShopError("You have none of these left.", 409)
        await self._owned.set_quantity(user.id, app, item.id, have - 1)
        result = Used(item=item.id, owned=have - 1)
        await self._owned.add_receipt(user.id, app, USE, use_id, item=item.id, result=result.model_dump(mode="json"))
        return result

    def _catalog(self, app: str) -> Catalog:
        catalog = self._catalogs.get(app)
        if catalog is None:
            raise ShopError("This app has no shop.", 404)
        return catalog

    def _item(self, app: str, item_id: str) -> CatalogItem:
        item = self._catalog(app).items.get(item_id)
        if item is None:
            raise ShopError("This shop sells no such item.", 404)
        return item

    async def _repeated(
        self, user: User, app: str, kind: str, request_id: uuid.UUID, item_id: str
    ) -> dict | None:
        """What a purchase or use sent before returned, or ``None`` when it is new."""
        receipt = await self._owned.receipt(user.id, app, kind, request_id)
        if receipt is None:
            return None
        if receipt.item != item_id:
            raise ShopError(f"This {kind}_id was used for another item.", 409)
        return receipt.result

    async def _balances(self, user: User) -> list[Amount]:
        return [Amount(currency=BAMBOO, amount=await self._garden.balance(user.id))]
