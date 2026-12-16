"""The combined server: which parts run, where they are mounted, shared engine.

The mobile API requires Postgres, so these tests never let it touch a database:
they check routing and use SQLite for the data server only.
"""

from __future__ import annotations

import httpx
import pytest
from pydantic import ValidationError

from common import db
from common.settings import ServerSettings

PG_URL = "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/never"


@pytest.fixture
async def env(tmp_path, monkeypatch):
    from app.core.config import get_settings as mobile_settings
    from kanjibase.core.config import get_settings as data_settings

    monkeypatch.setenv("KANTANJI_DATABASE_URL", PG_URL)
    monkeypatch.setenv("KANJIBASE_DATABASE_URL", f"sqlite+aiosqlite:///{(tmp_path / 'kb.sqlite').as_posix()}")
    monkeypatch.setenv("KANJIBASE_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("KANJIBASE_WEB_DIST_DIR", str(tmp_path / "no-web"))
    monkeypatch.setenv("KANJIBASE_ADMIN_PASSWORD", "admin-from-env")
    mobile_settings.cache_clear()
    data_settings.cache_clear()
    await db.dispose_all()
    yield
    await db.dispose_all()
    mobile_settings.cache_clear()
    data_settings.cache_clear()


async def _create_kb_tables():
    from kanjibase.db.base import Base
    from kanjibase.db.session import get_engine

    async with get_engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


def _client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def _paths(app) -> set[str]:
    return {getattr(r, "path", "") for r in app.routes}


async def test_both_parts(env):
    from server import create_server

    app = create_server(ServerSettings(serve_app=True, serve_data=True))
    paths = _paths(app)
    assert "/api/v1/auth/login" in paths and "/db" in paths
    await _create_kb_tables()
    async with _client(app) as client:
        assert (await client.get("/")).json()["service"] == "Kantanji API"
        assert (await client.get("/db/api/v1/stats")).json()["counts"] == {}
        assert (await client.get("/db", follow_redirects=False)).headers["location"] == "/db/"
        # The data API is not reachable at the mobile prefix and vice versa.
        assert (await client.get("/api/v1/stats")).status_code == 404
        assert (await client.get("/db/api/v1/decks")).status_code == 404


async def test_data_only(env):
    from server import create_server

    app = create_server(ServerSettings(serve_app=False, serve_data=True, data_root="kb/"))
    assert "/api/v1/auth/login" not in _paths(app)
    await _create_kb_tables()
    # Lifespan runs the data server's start-up (admin account created from env).
    async with app.router.lifespan_context(app):
        async with _client(app) as client:
            assert (await client.get("/", follow_redirects=False)).headers["location"] == "/kb/"
            assert (await client.get("/kb/api/v1/health")).json()["status"] == "ok"
            login = await client.post("/kb/api/v1/auth/login", json={"username": "admin", "password": "admin-from-env"})
            assert login.status_code == 200
            # Links handed to clients include the mount point.
            from kanjibase.core.config import get_settings

            assert get_settings().api_root == "/kb/api/v1"
            assert get_settings().downloads_root == "/kb/data"
            assert (await client.get("/kb/data/cs/some-ordering/anki")).status_code == 503


async def test_app_only_is_the_plain_mobile_app(env):
    from server import create_server

    app = create_server(ServerSettings(serve_app=True, serve_data=False))
    assert app.title == "Kantanji API"
    assert not any(p.startswith("/db") for p in _paths(app))


def test_switches_are_validated():
    with pytest.raises(ValidationError):
        ServerSettings(serve_app=False, serve_data=False)
    with pytest.raises(ValidationError):
        ServerSettings(data_root="/")


async def test_parts_share_one_engine_per_database(env, monkeypatch):
    from app.db.session import get_engine as mobile_engine
    from kanjibase.core.config import get_settings as data_settings
    from kanjibase.db.session import get_engine as data_engine

    assert mobile_engine() is not data_engine()  # different URLs in this env
    monkeypatch.delenv("KANJIBASE_DATABASE_URL")
    data_settings.cache_clear()
    assert data_settings().database_url == PG_URL  # falls back to the mobile URL
    assert mobile_engine() is data_engine()
