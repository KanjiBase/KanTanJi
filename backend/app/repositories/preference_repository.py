"""Account preferences persistence."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.preference import Preference


class PreferenceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self, user_id: uuid.UUID) -> list[Preference]:
        rows = await self._session.execute(
            select(
                models.UserPreference.key, models.UserPreference.value, models.UserPreference.changed_at
            )
            .where(models.UserPreference.user_id == user_id)
            .order_by(models.UserPreference.key)
        )
        return [Preference(key=key, value=value, changed_at=at) for key, value, at in rows]

    async def count_others(self, user_id: uuid.UUID, key: str) -> int:
        """How many preferences the account has besides this one."""
        return int(
            await self._session.scalar(
                select(func.count())
                .select_from(models.UserPreference)
                .where(models.UserPreference.user_id == user_id, models.UserPreference.key != key)
            )
            or 0
        )

    async def set_if_newer(
        self, user_id: uuid.UUID, key: str, value: dict[str, Any], changed_at: datetime
    ) -> None:
        """Keeps what is stored when it was changed later. One statement, so two
        devices syncing at once cannot both read the old value."""
        stmt = insert(models.UserPreference).values(
            user_id=user_id, key=key, value=value, changed_at=changed_at
        )
        await self._session.execute(
            stmt.on_conflict_do_update(
                index_elements=["user_id", "key"],
                set_={"value": stmt.excluded.value, "changed_at": stmt.excluded.changed_at},
                where=models.UserPreference.changed_at < stmt.excluded.changed_at,
            )
        )
