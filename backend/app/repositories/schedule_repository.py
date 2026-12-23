"""Schedules, and the answers they are worked out from."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import datetime
from typing import NamedTuple

from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.schedule import ItemState

#: Rows to an INSERT: Postgres takes 32767 parameters, and a row has 8.
_BATCH = 1000


class Answered(NamedTuple):
    item: str
    skill: str
    answered_at: datetime
    credit: float


class ScheduleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock(self, user_id: uuid.UUID) -> None:
        """One at a time for a user, until the transaction ends."""
        await self._session.execute(select(models.User.id).where(models.User.id == user_id).with_for_update())

    async def built_version(self, user_id: uuid.UUID) -> int | None:
        build = models.ScheduleBuild
        return await self._session.scalar(select(build.version).where(build.user_id == user_id))

    async def set_built_version(self, user_id: uuid.UUID, version: int) -> None:
        statement = insert(models.ScheduleBuild).values(user_id=user_id, version=version)
        await self._session.execute(
            statement.on_conflict_do_update(index_elements=["user_id"], set_={"version": statement.excluded.version})
        )

    async def answers(
        self, user_id: uuid.UUID, about: Iterable[tuple[str, str]] | None = None
    ) -> list[Answered]:
        """The user's answers about these (item, skill), or about any, in the
        order they were given."""
        event = models.AnswerEvent
        query = (
            select(event.item, event.skill, event.answered_at, event.credit)
            .where(event.user_id == user_id, event.item.is_not(None), event.skill.is_not(None))
            .order_by(event.item, event.skill, event.answered_at, event.id)
        )
        if about is not None:
            query = query.where(tuple_(event.item, event.skill).in_(sorted(about)))
        return [Answered(*row) for row in await self._session.execute(query)]

    async def last_self_graded_at(self, user_id: uuid.UUID) -> datetime | None:
        event = models.AnswerEvent
        return await self._session.scalar(
            select(func.max(event.answered_at)).where(event.user_id == user_id, event.self_graded)
        )

    async def states(self, user_id: uuid.UUID) -> list[ItemState]:
        row = models.ItemSchedule
        rows = await self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.item, row.skill)
            .execution_options(populate_existing=True)
        )
        return [ItemState.model_validate(one, from_attributes=True) for one in rows]

    async def clear(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(models.ItemSchedule).where(models.ItemSchedule.user_id == user_id))

    async def save(self, user_id: uuid.UUID, states: list[ItemState]) -> None:
        for start in range(0, len(states), _BATCH):
            statement = insert(models.ItemSchedule).values(
                [{"user_id": user_id, **state.model_dump()} for state in states[start : start + _BATCH]]
            )
            changed = ("stability", "difficulty", "last_reviewed_at", "reviews", "lapses")
            await self._session.execute(
                statement.on_conflict_do_update(
                    index_elements=["user_id", "item", "skill"],
                    set_={name: statement.excluded[name] for name in changed},
                )
            )

    async def learners(self) -> list[uuid.UUID]:
        """Everybody who has answered anything."""
        return list(await self._session.scalars(select(models.AnswerEvent.user_id).distinct()))
