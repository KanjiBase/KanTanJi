"""Shared set-up for the in-process test suites.

The library has one source, KanjiBase, so the suites get their library deck the
same way production does: an in-process KanjiBase (on a throwaway SQLite file,
so real KanjiBase data is never touched) is loaded with the sample course, a
release is tagged, and ``LibrarySync`` mirrors it into the app's database.

    from testlib import library_deck   # import before anything from app/
    DECK = library_deck()              # public id of the synced course deck

The deck is created once and then reused by every later run against the same
database. Point the suites at a database of their own
(``KANTANJI_DATABASE_URL=.../kantanji_test``): the development stack syncs its
own KanjiBase into its database, and archives library decks it does not know.
"""

from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

# Before anything imports the settings. KanjiBase goes to a scratch SQLite
# file; the app must not start its own background sync during a test run.
_SCRATCH = Path(tempfile.mkdtemp(prefix="kantanji-tests-kb-"))
os.environ["KANJIBASE_DATABASE_URL"] = f"sqlite+aiosqlite:///{(_SCRATCH / 'kb.sqlite').as_posix()}"
os.environ["KANJIBASE_STORAGE_DIR"] = str(_SCRATCH / "storage")
os.environ["KANJIBASE_WEB_DIST_DIR"] = str(_SCRATCH / "no-web")
os.environ["KANJIBASE_ADMIN_PASSWORD"] = ""
os.environ.setdefault("KANJIBASE_DATA_DIR", str(Path(__file__).resolve().parents[1] / "kanjibase" / "data"))
os.environ["KANTANJI_LIBRARY_SYNC_ENABLED"] = "false"

import httpx  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db import models  # noqa: E402
from app.db.session import dispose_engine, session_scope  # noqa: E402
from app.services.library_sync import KanjiBaseClient, LibrarySync  # noqa: E402
from common import db as common_db  # noqa: E402
from sample_content import load_sample  # noqa: E402

#: Release tag the suites' sample course is published under; how it is found again.
SAMPLE_RELEASE = "test-sample"

_deck: str | None = None


def migrate() -> None:
    """Bring the app's schema up to date (a fresh test database needs it)."""
    from alembic import command
    from alembic.config import Config

    config = Config(str(Path(__file__).resolve().parent / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).resolve().parent / "alembic"))
    command.upgrade(config, "head")


async def _existing() -> str | None:
    async with session_scope() as session:
        deck = await session.scalar(
            select(models.Deck).where(
                models.Deck.kind == models.DeckKind.library, models.Deck.kb_release == SAMPLE_RELEASE
            )
        )
        if deck is None:
            return None
        # Another suite's sync (library_sync_test) may have archived it.
        deck.archived_at = None
        return deck.slug


async def _create() -> str:
    from kanjibase.core.config import get_settings as get_kb_settings
    from kanjibase.db import session as kb_session
    from kanjibase.db.base import Base as KbBase
    from kanjibase.db.models import UserRole
    from kanjibase.main import create_app as create_kb_app
    from kanjibase.repositories import UserRepository
    from kanjibase.services.auth import AuthService

    kb_settings = get_kb_settings()
    async with kb_session.get_engine().begin() as connection:
        await connection.run_sync(KbBase.metadata.create_all)
    async with kb_session.session_scope() as session:
        auth = AuthService(UserRepository(session), kb_settings)
        admin = await auth.create_user(username="tests-admin", password="password123", role=UserRole.admin)
        headers = {"Authorization": f"Bearer {auth.token_for(admin)}"}

    transport = httpx.ASGITransport(app=create_kb_app(kb_settings))
    async with httpx.AsyncClient(transport=transport, base_url="http://kb/api/v1", timeout=120) as kb:
        await load_sample(kb, headers, release=SAMPLE_RELEASE)
        summary = await LibrarySync(get_settings(), KanjiBaseClient("http://kb/api/v1", client=kb)).run()
    if summary.error or not summary.courses:
        raise RuntimeError(f"Could not sync the sample course: {summary}")
    slug = await _existing()
    assert slug is not None
    return slug


def library_deck() -> str:
    """Public id of the sample course's library deck, creating it if needed."""
    global _deck
    if _deck is not None:
        return _deck
    migrate()

    async def run() -> str:
        try:
            return await _existing() or await _create()
        finally:
            await common_db.dispose_all()
            await dispose_engine()

    _deck = asyncio.run(run())
    return _deck
