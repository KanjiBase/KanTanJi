"""User persistence."""

from __future__ import annotations

import secrets
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.user import User, UserRole


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def to_domain(record: models.User) -> User:
        return User(
            id=str(record.id),
            username=record.username,
            display_name=record.display_name,
            role=UserRole(record.role.value),
            created_at=record.created_at,
        )

    async def get_by_id(self, user_id: str) -> models.User | None:
        try:
            parsed = uuid.UUID(user_id)
        except (ValueError, AttributeError, TypeError):
            return None
        return await self._session.get(models.User, parsed)

    async def delete(self, record: models.User) -> None:
        """Delete an account and, through the foreign keys, everything it owns."""
        # Its connect requests before its tokens, the order a poll takes them in
        # (``PersonalTokenRepository._lock_connect_requests``).
        await self._session.execute(
            select(models.ConnectRequest.id).where(models.ConnectRequest.user_id == record.id).with_for_update()
        )
        await self._session.execute(delete(models.User).where(models.User.id == record.id))
        await self._session.flush()

    async def count_admins(self) -> int:
        return int(
            await self._session.scalar(
                select(func.count()).select_from(models.User).where(models.User.role == models.UserRole.admin)
            )
            or 0
        )

    async def get_by_username(self, username: str) -> models.User | None:
        # Usernames are case-insensitive; a functional unique index backs this up.
        stmt = select(models.User).where(func.lower(models.User.username) == username.strip().lower())
        return await self._session.scalar(stmt)

    async def create(
        self,
        *,
        username: str,
        display_name: str,
        password_hash: str,
        role: UserRole = UserRole.student,
    ) -> models.User:
        record = models.User(
            username=username,
            display_name=display_name,
            password_hash=password_hash,
            role=models.UserRole(role.value),
        )
        self._session.add(record)
        await self._session.flush()
        return record

    async def ensure_system_user(self, user_id: uuid.UUID, username: str, display_name: str, password_hash: str) -> None:
        """Make a system account unless it exists. A learner may have taken its
        username first; it then takes one with a random suffix, which nobody can
        claim ahead of it as they could one derived from its public id."""
        if await self._session.get(models.User, user_id) is not None:
            return
        name = username
        while await self.get_by_username(name) is not None:
            name = f"{username[:23]} {secrets.token_hex(4)}"
        self._session.add(
            models.User(
                id=user_id,
                username=name,
                display_name=display_name,
                password_hash=password_hash,
                role=models.UserRole.teacher,
            )
        )
        await self._session.flush()
