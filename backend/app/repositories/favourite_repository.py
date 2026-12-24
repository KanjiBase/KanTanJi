"""Favourites persistence."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.favourite import Favourite


class FavouriteRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self, user_id: uuid.UUID) -> list[Favourite]:
        row = models.FavouriteItem
        rows = await self._session.execute(
            select(row.item, row.starred, row.changed_at).where(row.user_id == user_id).order_by(row.item)
        )
        return [Favourite(item=item, starred=starred, changed_at=at) for item, starred, at in rows]

    async def count_others(self, user_id: uuid.UUID, item: str) -> int:
        """How many items the account has a mark on, a star taken off included, besides this one."""
        row = models.FavouriteItem
        return int(
            await self._session.scalar(
                select(func.count()).select_from(row).where(row.user_id == user_id, row.item != item)
            )
            or 0
        )

    async def set_if_newer(self, user_id: uuid.UUID, item: str, starred: bool, changed_at: datetime) -> None:
        """Keeps what is stored when it was changed later. One statement, so two
        devices syncing at once cannot both read the old value."""
        stmt = insert(models.FavouriteItem).values(
            user_id=user_id, item=item, starred=starred, changed_at=changed_at
        )
        await self._session.execute(
            stmt.on_conflict_do_update(
                index_elements=["user_id", "item"],
                set_={"starred": stmt.excluded.starred, "changed_at": stmt.excluded.changed_at},
                where=models.FavouriteItem.changed_at < stmt.excluded.changed_at,
            )
        )
