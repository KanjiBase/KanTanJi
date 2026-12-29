"""Games' own saves, one per account and app."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models


@dataclass(frozen=True)
class StoredSave:
    version: int
    data: dict
    updated_at: datetime


class GameSaveRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_owner(self, user_id: str) -> None:
        """Holds the account's row until the transaction ends, so two first
        saves cannot both find none and both write version 1."""
        await self._session.execute(
            select(models.User.id).where(models.User.id == uuid.UUID(user_id)).with_for_update()
        )

    async def get(self, user_id: str, app: str) -> StoredSave | None:
        row = await self._session.get(models.GameSave, (uuid.UUID(user_id), app), populate_existing=True)
        return StoredSave(row.version, row.data, row.updated_at) if row else None

    async def put(self, user_id: str, app: str, *, version: int, data: dict, at: datetime) -> StoredSave:
        row = await self._session.get(models.GameSave, (uuid.UUID(user_id), app))
        if row is None:
            row = models.GameSave(user_id=uuid.UUID(user_id), app=app)
            self._session.add(row)
        row.version, row.data, row.updated_at = version, data, at
        await self._session.flush()
        return StoredSave(row.version, row.data, row.updated_at)
