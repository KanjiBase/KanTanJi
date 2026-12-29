"""Application entry point.

Run locally with::

    cd backend
    alembic upgrade head
    uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.api.ext.cors import CorsByPath
from app.api.ext.v1 import EXT_PREFIX, ext_router
from app.api.v1 import api_router
from app.core.config import Settings, get_settings
from app.db.seed import seed_all
from app.db.session import dispose_engine, get_engine, session_scope
from app.services import library_sync, word_proposals
from app.services.game_catalogs import load_catalogs

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings

    async with get_engine().connect() as connection:
        await connection.execute(text("SELECT 1"))
    logger.info("Connected to the database")

    if settings.seed_on_startup:
        # Idempotent: existing decks are left alone, plants are upserted.
        async with session_scope() as session:
            result = await seed_all(session, settings)
        logger.info("Seeding complete: %s", result)

    # The library follows KanjiBase's releases: look for a new one now and then.
    # Learners' words go the other way.
    background = []
    if settings.library_sync_enabled:
        background = [
            asyncio.create_task(library_sync.run_periodically(settings), name="library-sync"),
            asyncio.create_task(word_proposals.run_periodically(settings), name="word-proposals"),
        ]
        logger.info("Library source: KanjiBase at %s", settings.kanjibase_url)

    yield
    for task in background:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    await dispose_engine()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description="Backend for the Kantanji Japanese vocabulary learning app.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    # Read and checked here, so a broken catalogue stops the server at once
    # instead of failing the first purchase.
    app.state.game_catalogs = load_catalogs(settings.game_catalogs_dir)

    app.add_middleware(
        CorsByPath,
        open_prefix=EXT_PREFIX,
        origins=settings.cors_origins,
        # A cross-origin page only sees the headers listed here. The deck ETag
        # must be among them, or a web client served from another origin could
        # never revalidate its offline copies.
        expose=["ETag", "Retry-After"],
    )

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    app.include_router(ext_router, prefix=f"{EXT_PREFIX}/v1")

    @app.get("/", tags=["health"])
    def root() -> dict[str, str]:
        return {"status": "ok", "service": settings.app_name, "version": settings.version}

    @app.get(f"{settings.api_v1_prefix}/health", tags=["health"])
    async def health() -> dict[str, str]:
        async with get_engine().connect() as connection:
            await connection.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}

    return app


app = create_app()
