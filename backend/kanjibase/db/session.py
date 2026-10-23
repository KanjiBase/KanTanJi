"""Async engine and session management (engine shared via :mod:`common.db`)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from common import db
from kanjibase.core.config import get_settings


def _url() -> str:
    return get_settings().database_url


def get_engine() -> AsyncEngine:
    return db.engine_for(_url(), echo=get_settings().db_echo)


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    get_engine()
    return db.sessionmaker_for(_url())


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, committed on success."""
    async with get_sessionmaker()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Session for code outside a request (start-up, CLI, worker)."""
    async with get_sessionmaker()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def dispose_engine() -> None:
    await db.dispose(_url())
