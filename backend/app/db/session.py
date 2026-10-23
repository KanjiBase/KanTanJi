"""Async engine and session management.

The engine itself comes from :mod:`common.db`, so a data server running in the
same process on the same database shares its connection pool.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import get_settings
from common import db

logger = logging.getLogger(__name__)


def _url() -> str:
    return str(get_settings().database_url)


def get_engine() -> AsyncEngine:
    settings = get_settings()
    return db.engine_for(
        _url(),
        echo=settings.db_echo,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    get_engine()  # create with the mobile pool settings if this part is first
    return db.sessionmaker_for(_url())


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, rolled back on error."""
    async with get_sessionmaker()() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Session for code outside a request (start-up seeding, the CLI)."""
    async with get_sessionmaker()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def dispose_engine() -> None:
    """Close the pool and forget the engine.

    Pooled asyncpg connections belong to the event loop that opened them, so the
    engine must go too — otherwise a later ``asyncio.run`` would inherit
    connections bound to a loop that no longer exists.
    """
    await db.dispose(_url())
