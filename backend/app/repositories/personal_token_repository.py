"""Personal tokens persistence."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.personal_token import PersonalToken


@dataclass(frozen=True)
class StoredToken:
    token: PersonalToken
    user_id: str
    revoked_at: datetime | None


def _to_domain(row: models.PersonalToken) -> PersonalToken:
    return PersonalToken(
        id=str(row.id), name=row.name, app=row.app, scopes=list(row.scopes), created_at=row.created_at,
        expires_at=row.expires_at, last_used_at=row.last_used_at,
    )


class PersonalTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self, user_id: str, *, name: str, app: str, token_hash: str, scopes: list[str], expires_at: datetime | None
    ) -> PersonalToken:
        row = models.PersonalToken(
            user_id=uuid.UUID(user_id), name=name, app=app, token_hash=token_hash, scopes=scopes,
            expires_at=expires_at,
        )
        self._session.add(row)
        await self._session.flush()
        return _to_domain(row)

    async def list_unrevoked(self, user_id: str) -> list[PersonalToken]:
        row = models.PersonalToken
        rows = await self._session.scalars(
            select(row)
            .where(row.user_id == uuid.UUID(user_id), row.revoked_at.is_(None))
            .order_by(row.created_at.desc())
        )
        return [_to_domain(found) for found in rows]

    async def count_unrevoked(self, user_id: str) -> int:
        row = models.PersonalToken
        return int(
            await self._session.scalar(
                select(func.count())
                .select_from(row)
                .where(row.user_id == uuid.UUID(user_id), row.revoked_at.is_(None))
            )
            or 0
        )

    async def revoke(self, user_id: str, token_id: uuid.UUID, at: datetime) -> bool:
        """``False`` when the account has no such token still in force."""
        row = models.PersonalToken
        result = await self._session.execute(
            update(row)
            .where(row.id == token_id, row.user_id == uuid.UUID(user_id), row.revoked_at.is_(None))
            .values(revoked_at=at)
        )
        return bool(result.rowcount)

    async def by_hash(self, token_hash: str) -> StoredToken | None:
        found = await self._session.scalar(
            select(models.PersonalToken).where(models.PersonalToken.token_hash == token_hash)
        )
        if found is None:
            return None
        return StoredToken(_to_domain(found), str(found.user_id), found.revoked_at)

    async def mark_used(self, token_id: str, at: datetime) -> None:
        await self._session.execute(
            update(models.PersonalToken).where(models.PersonalToken.id == uuid.UUID(token_id)).values(last_used_at=at)
        )
