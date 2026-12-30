"""KanjiBase application factory.

Normally composed into the combined server (``backend/server.py``) and mounted
at ``/db``. It also runs standalone for debugging::

    cd backend
    alembic -n kanjibase upgrade head
    uvicorn kanjibase.main:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text

from kanjibase.api.downloads import router as downloads_router
from kanjibase.api.v1 import api_router
from kanjibase.core.config import Settings, get_settings
from kanjibase.core.errors import DomainError
from kanjibase.db.session import dispose_engine, get_engine, session_scope
from kanjibase.repositories import UserRepository
from kanjibase.services.auth import AuthService
from kanjibase.services.limits import BuildBudget
from kanjibase.services.publishing import publish_forever

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    async with get_engine().connect() as connection:
        await connection.execute(text("SELECT 1"))
    async with session_scope() as session:
        users = UserRepository(session)
        if await AuthService(users, settings).ensure_admin():
            logger.warning(
                "Created admin account %r from KANJIBASE_ADMIN_PASSWORD — change the password after signing in.",
                settings.admin_username,
            )
        elif not settings.admin_password and not await users.count():
            logger.warning("No accounts yet: set KANJIBASE_ADMIN_PASSWORD to create the admin on next start.")
    publisher = asyncio.create_task(publish_forever(settings)) if settings.publish_enabled and settings.inline_jobs else None
    yield
    if publisher is not None:
        publisher.cancel()
        with suppress(asyncio.CancelledError):
            await publisher
    await dispose_engine()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description="KanTanJi data server: versioned kanji & vocabulary, review workflow, generators.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    #: Packs built per requester in the last hour (see :mod:`kanjibase.services.limits`).
    app.state.build_budget = BuildBudget()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, "details": exc.details})

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    app.include_router(downloads_router, prefix=f"/{settings.downloads_path}")

    @app.get(f"{settings.api_v1_prefix}/health", tags=["health"])
    async def health() -> dict[str, str]:
        async with get_engine().connect() as connection:
            await connection.execute(text("SELECT 1"))
        return {"status": "ok", "service": settings.app_name, "version": settings.version}

    _mount_web(app, settings)
    return app


def _mount_web(app: FastAPI, settings: Settings) -> None:
    """Serve the built web UI (single-page app) when it exists."""
    dist = settings.web_dist_dir
    index = dist / "index.html"
    if not index.exists():
        return

    # Vite puts content hashes in every file under assets/, so those may be cached
    # forever. Everything else (index.html above all) must be revalidated on each
    # load: without an explicit header browsers cache it heuristically off
    # Last-Modified and keep pointing at bundles a new deploy has removed.
    assets = (dist / "assets").resolve()
    immutable = {"Cache-Control": "public, max-age=31536000, immutable"}
    revalidate = {"Cache-Control": "no-cache"}

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> FileResponse:
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and dist.resolve() in candidate.parents:
            headers = immutable if assets in candidate.parents else revalidate
            return FileResponse(candidate, headers=headers)
        return FileResponse(index, headers=revalidate)


app = create_app()
