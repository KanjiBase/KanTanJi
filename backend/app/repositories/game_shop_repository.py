"""What accounts own of the games' shops, and the purchases and uses made.

Changed only under the account's lock (``GardenService.lock``), so reading a
quantity and writing it back is one request at a time.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models


@dataclass(frozen=True)
class Receipt:
    item: str
    result: dict


class GameShopRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def owned(self, user_id: str, app: str) -> dict[str, int]:
        row = models.GameItem
        rows = await self._session.execute(
            select(row.item, row.quantity).where(row.user_id == uuid.UUID(user_id), row.app == app)
        )
        return {item: quantity for item, quantity in rows.all()}

    async def set_quantity(self, user_id: str, app: str, item: str, quantity: int) -> None:
        row = await self._session.scalar(
            select(models.GameItem).where(
                models.GameItem.user_id == uuid.UUID(user_id), models.GameItem.app == app, models.GameItem.item == item
            )
        )
        if row is None:
            self._session.add(models.GameItem(user_id=uuid.UUID(user_id), app=app, item=item, quantity=quantity))
        else:
            row.quantity = quantity
        await self._session.flush()

    async def receipt(self, user_id: str, app: str, kind: str, request_id: uuid.UUID) -> Receipt | None:
        row = await self._session.scalar(
            select(models.GameReceipt).where(
                models.GameReceipt.user_id == uuid.UUID(user_id),
                models.GameReceipt.app == app,
                models.GameReceipt.kind == kind,
                models.GameReceipt.request_id == request_id,
            )
        )
        return Receipt(item=row.item, result=row.result) if row else None

    async def add_receipt(
        self, user_id: str, app: str, kind: str, request_id: uuid.UUID, *, item: str, result: dict
    ) -> None:
        self._session.add(
            models.GameReceipt(
                user_id=uuid.UUID(user_id), app=app, kind=kind, request_id=request_id, item=item, result=result
            )
        )
        await self._session.flush()
