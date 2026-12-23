"""Persistence for the files of classes."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models


class ClassFileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def of_class(self, classroom_id: uuid.UUID) -> list[models.ClassFile]:
        file = models.ClassFile
        return list(
            await self._session.scalars(
                select(file).where(file.classroom_id == classroom_id).order_by(func.lower(file.name), file.created_at)
            )
        )

    async def get(self, classroom_id: uuid.UUID, file_id: uuid.UUID | None) -> models.ClassFile | None:
        file = await self._session.get(models.ClassFile, file_id) if file_id else None
        return file if file is not None and file.classroom_id == classroom_id else None

    async def by_id(self, file_id: uuid.UUID) -> models.ClassFile | None:
        return await self._session.get(models.ClassFile, file_id)

    async def add(self, **columns) -> models.ClassFile:
        file = models.ClassFile(**columns)
        self._session.add(file)
        await self._session.flush()
        await self._session.refresh(file)
        return file

    async def delete(self, file: models.ClassFile) -> None:
        await self._session.delete(file)
        await self._session.flush()

    async def lock_room_of(self, owner_id: uuid.UUID) -> bool:
        """Uploads of one teacher take turns, so that together they stay within
        the quota. False once the account is gone."""
        locked = select(models.User.id).where(models.User.id == owner_id).with_for_update()
        return await self._session.scalar(locked) is not None

    async def lock_content(self, digest: str) -> None:
        """Until the transaction ends nobody else stores or deletes this content."""
        await self._session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(digest, 0))))

    async def used_by(self, owner_id: uuid.UUID) -> int:
        """Bytes a teacher's files take; the same content in several classes is stored once."""
        file = models.ClassFile
        stored = select(file.digest, func.max(file.size).label("size")).where(file.owner_id == owner_id)
        rows = stored.group_by(file.digest).subquery()
        return int(await self._session.scalar(select(func.coalesce(func.sum(rows.c.size), 0))))

    async def owns(self, owner_id: uuid.UUID, digest: str) -> bool:
        file = models.ClassFile
        return bool(
            await self._session.scalar(
                select(func.count()).select_from(file).where(file.owner_id == owner_id, file.digest == digest)
            )
        )

    async def digests_owned_by(self, owner_id: uuid.UUID) -> list[str]:
        file = models.ClassFile
        return list(await self._session.scalars(select(file.digest).where(file.owner_id == owner_id).distinct()))

    async def in_use(self, digests: Iterable[str]) -> set[str]:
        file = models.ClassFile
        return set(await self._session.scalars(select(file.digest).where(file.digest.in_(list(digests))).distinct()))

    async def copy(self, source_id: uuid.UUID, target_id: uuid.UUID) -> dict[uuid.UUID, uuid.UUID]:
        """The files of one class to another, sharing their content; old id to new."""
        twins = {
            old.id: models.ClassFile(
                classroom_id=target_id, owner_id=old.owner_id, digest=old.digest, name=old.name, mime=old.mime,
                size=old.size, always_available=old.always_available,
            )
            for old in await self.of_class(source_id)
        }
        self._session.add_all(twins.values())
        await self._session.flush()
        return {old: new.id for old, new in twins.items()}
