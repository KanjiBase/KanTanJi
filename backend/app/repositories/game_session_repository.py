"""Game sessions persistence."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.game import GameState


@dataclass
class StoredSession:
    id: str
    user_id: str
    app: str
    expires_at: datetime
    finished_at: datetime | None
    state: GameState
    result: dict | None


def _to_domain(row: models.GameSession) -> StoredSession:
    return StoredSession(
        id=str(row.id), user_id=str(row.user_id), app=row.app, expires_at=row.expires_at,
        finished_at=row.finished_at, state=GameState.model_validate(row.state), result=row.result,
    )


class GameSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self, user_id: str, *, token_id: str | None, app: str, expires_at: datetime, state: GameState
    ) -> StoredSession:
        row = models.GameSession(
            user_id=uuid.UUID(user_id), token_id=uuid.UUID(token_id) if token_id else None, app=app,
            expires_at=expires_at, state=state.model_dump(mode="json"),
        )
        self._session.add(row)
        await self._session.flush()
        return _to_domain(row)

    async def get(self, user_id: str, session_id: str, *, lock: bool = False) -> StoredSession | None:
        """The account's session; locked until the transaction ends when asked,
        so two requests cannot both answer one question or both pay."""
        try:
            parsed = uuid.UUID(session_id)
        except ValueError:
            return None
        stmt = select(models.GameSession).where(
            models.GameSession.id == parsed, models.GameSession.user_id == uuid.UUID(user_id)
        )
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        row = await self._session.scalar(stmt)
        return _to_domain(row) if row else None

    async def save_state(self, session_id: str, state: GameState) -> None:
        row = await self._session.get(models.GameSession, uuid.UUID(session_id))
        assert row is not None
        row.state = state.model_dump(mode="json")
        await self._session.flush()

    async def finish(self, session_id: str, at: datetime, result: dict) -> None:
        row = await self._session.get(models.GameSession, uuid.UUID(session_id))
        assert row is not None
        row.finished_at, row.result = at, result
        await self._session.flush()

    async def last_practised(self, user_id: str, deck_ids: list[uuid.UUID]) -> dict[uuid.UUID, datetime]:
        """When the account last answered anything in each of these decks it ever did."""
        row = models.AnswerEvent
        found = await self._session.execute(
            select(row.deck_id, func.max(row.answered_at))
            .where(row.user_id == uuid.UUID(user_id), row.deck_id.in_(deck_ids))
            .group_by(row.deck_id)
        )
        return {deck_id: at for deck_id, at in found.all()}

    async def lock_owner(self, user_id: str) -> None:
        """Holds the account's row until the transaction ends, so two requests
        cannot both count the sessions and both start one past the limit."""
        await self._session.execute(
            select(models.User.id).where(models.User.id == uuid.UUID(user_id)).with_for_update()
        )

    async def count_started_since(self, user_id: str, since: datetime) -> int:
        row = models.GameSession
        return int(
            await self._session.scalar(
                select(func.count()).select_from(row).where(row.user_id == uuid.UUID(user_id), row.created_at >= since)
            )
            or 0
        )

    async def count_open(self, user_id: str, now: datetime) -> int:
        row = models.GameSession
        return int(
            await self._session.scalar(
                select(func.count())
                .select_from(row)
                .where(row.user_id == uuid.UUID(user_id), row.finished_at.is_(None), row.expires_at > now)
            )
            or 0
        )

    async def delete_ended_before(self, user_id: str, before: datetime) -> None:
        """Sessions over long ago: what they paid and taught is recorded elsewhere."""
        row = models.GameSession
        await self._session.execute(
            delete(row).where(row.user_id == uuid.UUID(user_id), row.expires_at < before)
        )
