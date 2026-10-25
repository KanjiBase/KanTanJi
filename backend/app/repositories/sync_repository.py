"""Receipts for operations synced from a device."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models


class SyncRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: uuid.UUID, op_id: uuid.UUID) -> models.SyncReceipt | None:
        return await self._session.get(models.SyncReceipt, (user_id, op_id))

    async def add(
        self,
        *,
        user_id: uuid.UUID,
        op_id: uuid.UUID,
        kind: str,
        status: str,
        result: dict,
        client_created_at: datetime | None,
    ) -> models.SyncReceipt:
        receipt = models.SyncReceipt(
            user_id=user_id,
            op_id=op_id,
            kind=kind,
            status=status,
            result=result,
            client_created_at=client_created_at,
        )
        self._session.add(receipt)
        await self._session.flush()
        return receipt
