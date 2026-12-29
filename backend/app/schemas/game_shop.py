"""A game's shop and its save, on the external API (``docs/ext-api.md``)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.game import Amount
from app.services.game_catalogs import ItemKind


class ShopItem(BaseModel):
    id: str
    name: str
    kind: ItemKind
    price: int
    requires: list[str]
    max_stack: int
    owned: int


class Shop(BaseModel):
    items: list[ShopItem]
    #: Empty without ``progress:read``.
    balances: list[Amount]


class PurchaseRequest(BaseModel):
    #: Made by the game: sent again, it gets the first result back.
    purchase_id: uuid.UUID


class Purchase(BaseModel):
    item: str
    owned: int
    spent: int
    #: Empty without ``progress:read``.
    balances: list[Amount]


class UseRequest(BaseModel):
    use_id: uuid.UUID


class Used(BaseModel):
    item: str
    owned: int


class GameSaveView(BaseModel):
    #: 0 before the first save.
    version: int
    data: dict
    updated_at: datetime | None


class GameSaveWrite(BaseModel):
    #: The version last read.
    version: int
    data: dict


class GameSaved(BaseModel):
    version: int
    updated_at: datetime
