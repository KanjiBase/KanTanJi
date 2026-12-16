"""Test fixtures.

Every test gets a fresh database: a throwaway SQLite file by default, or the
``kb`` schema of the Postgres named by ``KANJIBASE_TEST_DATABASE_URL`` (built
once, emptied before each test) to exercise the production driver.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text

from common import db as common_db
from kanjibase.core.config import DB_SCHEMA, get_settings
from kanjibase.db import session as db_session
from kanjibase.db.base import Base
from kanjibase.db.models import UserRole
from kanjibase.external.reference import ReferenceData, get_reference
from kanjibase.main import create_app
from kanjibase.repositories import UserRepository
from kanjibase.services.auth import AuthService

FIXTURES = Path(__file__).parent / "fixtures"
#: kanjibase/data in the repository root.
DATA_DIR = Path(__file__).resolve().parents[3] / "kanjibase" / "data"


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def reference() -> ReferenceData:
    """The real bundled dictionaries (compiled extracts in kanjibase/data)."""
    return get_reference(DATA_DIR, "cs")


@pytest.fixture
def empty_reference() -> ReferenceData:
    return ReferenceData()


_postgres_schema_ready = False


async def _reset_postgres(connection) -> None:
    """Empty every table; the schema itself is built once per session.

    Rebuilding the schema for each of several hundred tests is what makes a
    Postgres run slow, while emptying the tables gives the same fresh state.
    """
    global _postgres_schema_ready
    if not _postgres_schema_ready:
        await connection.execute(text(f"DROP SCHEMA IF EXISTS {DB_SCHEMA} CASCADE"))
        await connection.execute(text(f"CREATE SCHEMA {DB_SCHEMA}"))
        await connection.run_sync(Base.metadata.create_all)
        _postgres_schema_ready = True
        return
    tables = ", ".join(f"{DB_SCHEMA}.{table.name}" for table in Base.metadata.sorted_tables)
    await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def settings(tmp_path, monkeypatch):
    url = os.environ.get("KANJIBASE_TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{(tmp_path / 'kb.sqlite').as_posix()}"
    monkeypatch.setenv("KANJIBASE_DATABASE_URL", url)
    monkeypatch.setenv("KANJIBASE_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("KANJIBASE_WEB_DIST_DIR", str(tmp_path / "no-web"))
    monkeypatch.setenv("KANJIBASE_DATA_DIR", str(DATA_DIR))
    monkeypatch.setenv("KANJIBASE_ADMIN_PASSWORD", "")
    monkeypatch.setenv("KANJIBASE_PUBLISH_ENABLED", "false")
    get_settings.cache_clear()
    await common_db.dispose_all()
    settings = get_settings()

    engine = db_session.get_engine()
    async with engine.begin() as connection:
        if settings.is_sqlite:
            await connection.run_sync(Base.metadata.create_all)
        else:
            await _reset_postgres(connection)
    yield settings
    await common_db.dispose_all()
    get_settings.cache_clear()


@pytest.fixture
async def app(settings):
    return create_app(settings)


@pytest.fixture
async def client(app) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test/api/v1") as c:
        yield c


async def _make_user(settings, username: str, role: UserRole) -> str:
    async with db_session.session_scope() as session:
        auth = AuthService(UserRepository(session), settings)
        user = await auth.create_user(username=username, password="password123", role=role)
        return auth.token_for(user)


@pytest.fixture
async def admin_headers(settings) -> dict[str, str]:
    return {"Authorization": f"Bearer {await _make_user(settings, 'admin', UserRole.admin)}"}


@pytest.fixture
async def reviewer_headers(settings) -> dict[str, str]:
    return {"Authorization": f"Bearer {await _make_user(settings, 'reviewer', UserRole.reviewer)}"}


@pytest.fixture
async def contributor_headers(settings) -> dict[str, str]:
    return {"Authorization": f"Bearer {await _make_user(settings, 'contrib', UserRole.contributor)}"}


ANON = {"X-KB-Client": "browser-token-1", "X-KB-Name": "Jana"}
ANON_OTHER = {"X-KB-Client": "browser-token-2"}


def kanji_doc(char: str = "一", meaning: str = "jedna", **extra) -> dict:
    return {"char": char, "meaning": {"cs": meaning}, "onyomi": ["イチ"], "kunyomi": ["ひと・つ"], **extra}


def vocab_doc(kanji: str = "一", tango: str = "一<いち>", meaning: str = "jedna", **extra) -> dict:
    return {"kanji": kanji, "tango": tango, "meaning": {"cs": meaning}, **extra}


async def seed(client, reviewer_headers, changes: list[dict]) -> dict:
    """Propose and merge in one go; returns the merged proposal detail."""
    response = await client.post("/proposals", json={"title": "seed", "changes": changes}, headers=reviewer_headers)
    assert response.status_code == 201, response.text
    proposal_id = response.json()["id"]
    merged = await client.post(f"/proposals/{proposal_id}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text
    return merged.json()["proposal"]
