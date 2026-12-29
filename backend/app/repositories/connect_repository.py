"""Requests of games to be connected to an account (the device-code flow)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models


@dataclass(frozen=True)
class StoredConnect:
    id: str
    user_code: str
    app: str
    name: str
    scopes: list[str]
    status: str
    expires_at: datetime
    last_polled_at: datetime | None
    token_id: str | None


def _to_domain(row: models.ConnectRequest) -> StoredConnect:
    return StoredConnect(
        id=str(row.id), user_code=row.user_code, app=row.app, name=row.name, scopes=list(row.scopes),
        status=row.status, expires_at=row.expires_at, last_polled_at=row.last_polled_at,
        token_id=str(row.token_id) if row.token_id else None,
    )


class ConnectRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self, *, device_code_hash: str, user_code: str, app: str, name: str, scopes: list[str], expires_at: datetime
    ) -> StoredConnect:
        row = models.ConnectRequest(
            device_code_hash=device_code_hash, user_code=user_code, app=app, name=name, scopes=scopes,
            status="pending", expires_at=expires_at,
        )
        self._session.add(row)
        await self._session.flush()
        return _to_domain(row)

    async def user_code_taken(self, user_code: str) -> bool:
        row = models.ConnectRequest
        return (await self._session.scalar(select(row.id).where(row.user_code == user_code))) is not None

    async def by_device_code_hash(self, device_code_hash: str) -> StoredConnect | None:
        """Locked until the transaction ends, so a token is handed out once."""
        return await self._one(models.ConnectRequest.device_code_hash == device_code_hash, lock=True)

    async def by_user_code(self, user_code: str, *, lock: bool = False) -> StoredConnect | None:
        return await self._one(models.ConnectRequest.user_code == user_code, lock=lock)

    async def _one(self, condition, *, lock: bool) -> StoredConnect | None:
        stmt = select(models.ConnectRequest).where(condition)
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        row = await self._session.scalar(stmt)
        return _to_domain(row) if row else None

    async def mark_polled(self, request_id: str, at: datetime) -> None:
        await self._update(request_id, last_polled_at=at)

    async def approve(self, request_id: str, *, user_id: str, token_id: str, scopes: list[str]) -> None:
        """``scopes``: what was granted, which may be less than was asked."""
        await self._update(
            request_id, status="approved", user_id=uuid.UUID(user_id), token_id=uuid.UUID(token_id), scopes=scopes
        )

    async def deny(self, request_id: str, *, user_id: str) -> None:
        await self._update(request_id, status="denied", user_id=uuid.UUID(user_id))

    async def collected(self, request_id: str) -> None:
        await self._update(request_id, status="collected")

    async def _update(self, request_id: str, **values) -> None:
        await self._session.execute(
            update(models.ConnectRequest).where(models.ConnectRequest.id == uuid.UUID(request_id)).values(**values)
        )

    async def lock_uncollected_tokens(self, now: datetime) -> list[str]:
        """The tokens of requests approved but expired before the game
        collected them, whose keys nobody was ever shown. The requests are
        locked, as a poll locks them before their token; one a poll holds is
        skipped, that poll drops its token itself."""
        row = models.ConnectRequest
        found = await self._session.scalars(
            select(row.token_id)
            .where(row.status == "approved", row.expires_at <= now, row.token_id.is_not(None))
            .with_for_update(skip_locked=True)
        )
        return [str(token_id) for token_id in found]

    async def delete_expired_before(self, before: datetime) -> None:
        """Requests over long ago: what an approved one made is a token now."""
        await self._session.execute(delete(models.ConnectRequest).where(models.ConnectRequest.expires_at < before))
