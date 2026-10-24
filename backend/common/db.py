"""Database engines shared by both server parts.

Engines are cached per URL, so when the mobile API and the data server point at
the same database they share one connection pool. Each part keeps its own
session helpers (they commit differently); only the engine is common.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

#: Postgres schemas used by the parts. SQLite has none, so they are mapped to
#: the default schema there (the KanjiBase test suite runs on SQLite).
SQLITE_SCHEMA_MAP = {"kb": None}

_engines: dict[str, AsyncEngine] = {}
_sessionmakers: dict[str, async_sessionmaker[AsyncSession]] = {}


def is_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


def engine_for(url: str, *, echo: bool = False, **pool: Any) -> AsyncEngine:
    """The engine for ``url``, created on first use.

    Pool options (``pool_size``, ``max_overflow``) of the first caller win; a
    second part asking for the same URL reuses that pool.
    """
    engine = _engines.get(url)
    if engine is not None:
        return engine
    if is_sqlite(url):
        engine = create_async_engine(url, echo=echo)

        @event.listens_for(engine.sync_engine, "connect")
        def _enable_foreign_keys(dbapi_connection, _record) -> None:  # pragma: no cover - driver hook
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        engine = engine.execution_options(schema_translate_map=SQLITE_SCHEMA_MAP)
    else:
        engine = create_async_engine(url, echo=echo, pool_pre_ping=True, **pool)
    _engines[url] = engine
    return engine


def sessionmaker_for(url: str, **engine_options: Any) -> async_sessionmaker[AsyncSession]:
    maker = _sessionmakers.get(url)
    if maker is None:
        maker = _sessionmakers[url] = async_sessionmaker(
            bind=engine_for(url, **engine_options),
            expire_on_commit=False,  # keeps loaded objects usable after commit
            autoflush=False,
        )
    return maker


async def dispose(url: str) -> None:
    """Close and forget one engine (pooled connections belong to the event loop
    that opened them, so a later ``asyncio.run`` must not inherit them)."""
    engine = _engines.pop(url, None)
    _sessionmakers.pop(url, None)
    if engine is not None:
        await engine.dispose()


async def dispose_all() -> None:
    for url in list(_engines):
        await dispose(url)


async def wait_for(url: str, timeout: float = 60) -> None:
    """Block until the database answers (container start-up)."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            async with engine_for(url).connect() as connection:
                await connection.execute(text("SELECT 1"))
            return
        except Exception:
            if time.monotonic() > deadline:
                raise
            await asyncio.sleep(1)
