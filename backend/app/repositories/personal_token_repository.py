"""Personal tokens persistence."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.personal_token import PersonalToken


@dataclass(frozen=True)
class StoredToken:
    token: PersonalToken
    user_id: str


def _to_domain(row: models.PersonalToken) -> PersonalToken:
    return PersonalToken(
        id=str(row.id), name=row.name, app=row.app, scopes=list(row.scopes), created_at=row.created_at,
        expires_at=row.expires_at, last_used_at=row.last_used_at,
    )


class PersonalTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_owner(self, user_id: str) -> str | None:
        """Holds the account's row until the transaction ends and returns its
        password hash as it is now. Two token requests then cannot both count
        and both add one past the limit, and a password change (which writes
        the row) cannot slip between checking the password and adding a token."""
        return await self._session.scalar(
            select(models.User.password_hash)
            .where(models.User.id == uuid.UUID(user_id))
            .with_for_update()
            .execution_options(populate_existing=True)
        )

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

    async def list(self, user_id: str) -> list[PersonalToken]:
        row = models.PersonalToken
        rows = await self._session.scalars(
            select(row).where(row.user_id == uuid.UUID(user_id)).order_by(row.created_at.desc())
        )
        return [_to_domain(found) for found in rows]

    async def count(self, user_id: str) -> int:
        row = models.PersonalToken
        return int(
            await self._session.scalar(select(func.count()).select_from(row).where(row.user_id == uuid.UUID(user_id)))
            or 0
        )

    async def delete(self, user_id: str, token_id: uuid.UUID) -> bool:
        """``False`` when the account has no such token."""
        row = models.PersonalToken
        mine = (row.id == token_id) & (row.user_id == uuid.UUID(user_id))
        await self._lock_connect_requests(mine)
        result = await self._session.execute(delete(row).where(mine))
        return bool(result.rowcount)

    async def delete_all(self, user_id: str) -> None:
        mine = models.PersonalToken.user_id == uuid.UUID(user_id)
        await self._lock_connect_requests(mine)
        await self._session.execute(delete(models.PersonalToken).where(mine))

    async def delete_ids(self, token_ids: list[uuid.UUID]) -> None:
        chosen = models.PersonalToken.id.in_(token_ids)
        await self._lock_connect_requests(chosen)
        await self._session.execute(delete(models.PersonalToken).where(chosen))

    async def _lock_connect_requests(self, tokens) -> None:
        """The connect requests that made these tokens, before the tokens go.

        Deleting a token clears ``connect_requests.token_id`` (``ON DELETE SET
        NULL``), which locks the request after the token. A poll locks the
        request and then writes the token; taken in that order here too, the
        two queue instead of deadlocking.
        """
        made = select(models.PersonalToken.id).where(tokens)
        await self._session.execute(
            select(models.ConnectRequest.id).where(models.ConnectRequest.token_id.in_(made)).with_for_update()
        )

    async def by_hash(self, token_hash: str) -> StoredToken | None:
        found = await self._session.scalar(
            select(models.PersonalToken).where(models.PersonalToken.token_hash == token_hash)
        )
        return StoredToken(_to_domain(found), str(found.user_id)) if found else None

    async def set_hash(self, token_id: uuid.UUID, token_hash: str) -> bool:
        """``False`` when there is no such token."""
        result = await self._session.execute(
            update(models.PersonalToken).where(models.PersonalToken.id == token_id).values(token_hash=token_hash)
        )
        return bool(result.rowcount)

    async def mark_used(self, token_id: str, at: datetime) -> None:
        await self._session.execute(
            update(models.PersonalToken).where(models.PersonalToken.id == uuid.UUID(token_id)).values(last_used_at=at)
        )
