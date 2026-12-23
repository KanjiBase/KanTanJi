"""Quizzes being taken, whole: nothing asks for a part of one."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from pydantic import TypeAdapter
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.quiz import QuizSession
from app.repositories.classroom_repository import as_uuid

_STATE = TypeAdapter(QuizSession)

#: Anybody can start one without an account, so only the newest are kept.
GUEST_SESSIONS = 500


class QuizSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, quiz: QuizSession, *, keep_days: int) -> None:
        """Also clears away what nobody came back to."""
        row = models.QuizSessionRow
        await self._session.execute(
            delete(row).where(row.created_at < datetime.now(timezone.utc) - timedelta(days=keep_days))
        )
        if quiz.owner_id is None:
            newest = (
                select(row.id).where(row.owner_id.is_(None)).order_by(row.created_at.desc()).limit(GUEST_SESSIONS - 1)
            )
            await self._session.execute(delete(row).where(row.owner_id.is_(None), row.id.not_in(newest)))
        self._session.add(
            row(
                id=uuid.UUID(quiz.id),
                owner_id=uuid.UUID(quiz.owner_id) if quiz.owner_id else None,
                state=_STATE.dump_python(quiz, mode="json"),
                created_at=quiz.created_at,
            )
        )
        await self._session.flush()

    async def get(self, session_id: str, *, lock: bool = False) -> QuizSession | None:
        key = as_uuid(session_id)
        if key is None:
            return None
        query = select(models.QuizSessionRow.state).where(models.QuizSessionRow.id == key)
        state = await self._session.scalar(query.with_for_update() if lock else query)
        return None if state is None else _STATE.validate_python(state)

    async def save(self, quiz: QuizSession) -> None:
        await self._session.execute(
            update(models.QuizSessionRow)
            .where(models.QuizSessionRow.id == uuid.UUID(quiz.id))
            .values(state=_STATE.dump_python(quiz, mode="json"))
        )
