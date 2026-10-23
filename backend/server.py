"""Combined entry point: the mobile app API and/or the KanjiBase data server.

    uvicorn server:app --port 8000

Environment switches (see :mod:`common.settings`):

* both parts (default): mobile API at ``/api/v1``, data server at ``/db``
  (API ``/db/api/v1``, web UI ``/db/``);
* ``KANTANJI_SERVE_APP=false``: data server only (``/`` redirects to ``/db/``);
* ``KANTANJI_SERVE_DATA=false``: exactly the mobile API, as ``app.main:app``.

Each part stays a complete FastAPI app (``app.main.create_app``,
``kanjibase.main.create_app``); this module only composes them. Starlette does
not run the lifespan of a mounted app, so the root lifespan runs both.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from common import db
from common.settings import ServerSettings, get_server_settings


def _data_app(root: str) -> FastAPI:
    from kanjibase.core.config import get_settings as get_data_settings
    from kanjibase.main import create_app as create_data_app

    settings = get_data_settings()
    settings.public_root = root
    return create_data_app(settings)


def create_server(settings: ServerSettings | None = None) -> FastAPI:
    settings = settings or get_server_settings()
    parts: list[FastAPI] = []

    if settings.serve_app:
        from app.main import create_app as create_mobile_app

        mobile = create_mobile_app()
        parts.append(mobile)
    data = _data_app(settings.data_root) if settings.serve_data else None
    if data is not None:
        parts.append(data)

    if not settings.serve_data:
        return parts[0]  # mobile only: nothing to compose

    # Captured before the mobile app's own lifespan is replaced below.
    lifespans = [(part, part.router.lifespan_context) for part in parts]

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            for part, context in lifespans:
                await stack.enter_async_context(context(part))
            yield
        await db.dispose_all()

    if settings.serve_app:
        root = mobile
        root.router.lifespan_context = lifespan
    else:
        root = FastAPI(title="KanTanJi data server", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

        @root.get("/", include_in_schema=False)
        async def to_data() -> RedirectResponse:
            return RedirectResponse(f"{settings.data_root}/")

    @root.get(settings.data_root, include_in_schema=False)
    async def data_slash() -> RedirectResponse:
        return RedirectResponse(f"{settings.data_root}/")

    root.mount(settings.data_root, data)
    root.state.server_settings = settings
    return root


app = create_server()
