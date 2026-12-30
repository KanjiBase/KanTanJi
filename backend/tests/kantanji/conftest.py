"""What the KanTanJi tests that go through the API share."""

from __future__ import annotations

import uuid

import httpx
import pytest


def exercise(deck_id: str, **settings) -> dict:
    """A step to give a unit; ``None`` settings are left out."""
    return {
        "kind": "exercise", "deck_id": deck_id,
        "settings": {name: value for name, value in settings.items() if value is not None},
    }


@pytest.fixture
async def api(monkeypatch, tmp_path):
    monkeypatch.setenv("KANTANJI_CLASS_FILES_DIR", str(tmp_path / "class-files"))
    monkeypatch.setenv("KANTANJI_LIBRARY_SYNC_ENABLED", "false")
    from app.core.config import get_settings
    from app.main import create_app
    from common import db

    get_settings.cache_clear()
    await db.dispose_all()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test/api/v1"
    ) as client:
        yield client
    await db.dispose_all()
    get_settings.cache_clear()


@pytest.fixture
async def ext(api):
    """A client of the external API (``/api/ext/v1``), with its rate limits reset."""
    from app.api.ext.limits import connect_limiter, limiter

    limiter.clear()
    connect_limiter.clear()
    async with httpx.AsyncClient(transport=api._transport, base_url="http://test/api/ext/v1") as client:
        yield client
    limiter.clear()
    connect_limiter.clear()


@pytest.fixture
def settings_env(monkeypatch):
    """Changes settings for one test: ``settings_env(game_bamboo_per_day=15)``."""
    from app.core.config import get_settings

    def change(**values):
        for name, value in values.items():
            monkeypatch.setenv(f"KANTANJI_{name.upper()}", str(value))
        get_settings.cache_clear()

    yield change
    get_settings.cache_clear()


@pytest.fixture
def register(api):
    """Makes an account of a role and returns its authorisation header."""

    async def make(role: str) -> dict:
        response = await api.post(
            "/auth/register",
            json={"username": f"{role}_{uuid.uuid4().hex[:8]}", "password": "password123", "role": role},
        )
        assert response.status_code == 201, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return make


@pytest.fixture
async def classroom(api, register):
    teacher, student = await register("teacher"), await register("student")
    room = (await api.post("/classrooms", json={"name": "Class"}, headers=teacher)).json()
    joined = await api.post("/classrooms/join", json={"join_code": room["join_code"]}, headers=student)
    assert joined.status_code == 200, joined.text
    return {"id": room["id"], "teacher": teacher, "student": student}


@pytest.fixture
async def course(api):
    """Makes a library course: ``{lesson key: [(surface, reading, meaning), ...]}``,
    a word's first character being the kanji it belongs to."""
    from sqlalchemy import delete, select

    from app.db import models
    from app.db.session import session_scope

    made = []

    async def make(lessons: dict[str, list[tuple[str, str, str]]], **fields) -> dict:
        async with session_scope() as session:
            deck = models.Deck(
                slug=f"course-{uuid.uuid4().hex[:8]}", title="Course", kind=models.DeckKind.library,
                coverage=[{"language": "cs", "percent": 100}], **{"titles": {"en": "Course"}, **fields},
            )
            session.add(deck)
            await session.flush()
            made.append(deck.id)
            words = {}
            for position, (key, taught) in enumerate(lessons.items()):
                lesson = models.DeckLesson(deck_id=deck.id, key=key, name=f"Lesson {key}", position=position)
                session.add(lesson)
                await session.flush()
                for surface, reading, meaning in taught:
                    kanji = await session.scalar(
                        select(models.Kanji).where(models.Kanji.character == surface[0])
                    )
                    if kanji is None:
                        kanji = models.Kanji(character=surface[0])
                        session.add(kanji)
                        await session.flush()
                    entry = models.DeckKanji(
                        deck_id=deck.id, kanji_id=kanji.id, position=len(words), lesson_id=lesson.id
                    )
                    session.add(entry)
                    await session.flush()
                    word = models.VocabItem(
                        deck_kanji_id=entry.id, position=0, tango_raw=surface, surface=surface,
                        reading=reading, imi=meaning, meanings={"cs": meaning},
                        segments=[{"text": surface, "ruby": reading}], kb_entity_id=str(uuid.uuid4()),
                    )
                    session.add(word)
                    await session.flush()
                    words[surface] = str(word.id)
            return {"slug": deck.slug, "id": deck.id, "words": words}

    yield make
    async with session_scope() as session:
        await session.execute(delete(models.Deck).where(models.Deck.id.in_(made)))


@pytest.fixture
def own_deck(api):
    """Imports a deck for its owner, with lessons L1 and L2, one kanji each,
    and a word without kanji in L2; returns its id."""

    async def make(owner: dict) -> str:
        entries = [
            {"kanji": "山", "kunyomi": ["やま"], "onyomi": [], "lesson": "L1",
             "vocab": [{"tango": "山<やま>", "imi": "hora"}]},
            {"kanji": "川", "kunyomi": ["かわ"], "onyomi": [], "lesson": "L2",
             "vocab": [{"tango": "川<かわ>", "imi": "řeka"}]},
            {"kanji": "", "vocab": [
                {"tango": "それ", "imi": "tamto", "lesson": "L1"},
                {"tango": "これ", "imi": "tohle", "lesson": "L2"},
            ]},
        ]
        response = await api.post(
            "/decks/import", json={"slug": "own", "title": "Own", "entries": entries}, headers=owner
        )
        assert response.status_code == 201, response.text
        return response.json()["deck"]["id"]

    return make


@pytest.fixture
def plan(api):
    """Makes the given units the whole curriculum of a class; returns it."""

    async def make(room: dict, *units: dict) -> dict:
        path, auth = f"/classrooms/{room['id']}", room["teacher"]
        for unit in (await api.get(f"{path}/curriculum", headers=auth)).json()["units"]:
            gone = await api.delete(f"{path}/units/{unit['id']}", params={"work": "keep"}, headers=auth)
            assert gone.status_code == 200, gone.text
        curriculum: dict = {"units": []}
        for unit in units:
            response = await api.post(f"{path}/units", json={"title": "Unit", **unit}, headers=auth)
            assert response.status_code == 201, response.text
            curriculum = response.json()
        return curriculum

    return make


@pytest.fixture
def study(plan):
    """Has a class study these decks (``deck_id`` and what is chosen of it) in one open unit."""

    async def make(room: dict, *studies: dict) -> dict:
        return await plan(room, {"items": [exercise(**study) for study in studies]})

    return make


@pytest.fixture
async def kanjibase(api, monkeypatch, tmp_path):
    """An empty KanjiBase the app asks for words, on a SQLite file of its own.

    ``add(**word)`` merges a word into it and returns its entity id."""
    from types import SimpleNamespace

    from app.services import kanjibase_words
    from app.services.library_sync import KanjiBaseClient
    from kanjibase.core.config import get_settings
    from kanjibase.db import session as kb_session
    from kanjibase.db.base import Base
    from kanjibase.db.models import UserRole
    from kanjibase.main import create_app
    from kanjibase.repositories import UserRepository
    from kanjibase.services.auth import AuthService

    monkeypatch.setenv("KANJIBASE_DATABASE_URL", f"sqlite+aiosqlite:///{(tmp_path / 'kb.sqlite').as_posix()}")
    monkeypatch.setenv("KANJIBASE_STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("KANJIBASE_WEB_DIST_DIR", str(tmp_path / "no-web"))
    monkeypatch.setenv("KANJIBASE_ADMIN_PASSWORD", "")
    monkeypatch.setenv("KANJIBASE_PUBLISH_ENABLED", "false")
    get_settings.cache_clear()
    async with kb_session.get_engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with kb_session.session_scope() as session:
        auth = AuthService(UserRepository(session), get_settings())
        reviewer = await auth.create_user(username="reviewer", password="password123", role=UserRole.reviewer)
        headers = {"Authorization": f"Bearer {auth.token_for(reviewer)}"}
        # The account KanTanJi suggests words with.
        await auth.create_user(
            username="kantanji", password="password123", role=UserRole.contributor, display_name="KanTanJi learner"
        )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(get_settings())), base_url="http://kb/api/v1"
    ) as client:
        monkeypatch.setattr(
            kanjibase_words, "client_for", lambda settings, **_: KanjiBaseClient("http://kb/api/v1", client=client)
        )

        async def add(**word) -> str:
            entity_id = str(uuid.uuid4())
            change = {"op": "create", "entity_type": "vocab", "entity_id": entity_id, "data": word}
            made = await client.post("/proposals", json={"changes": [change]}, headers=headers)
            assert made.status_code == 201, made.text
            merged = await client.post(f"/proposals/{made.json()['id']}/merge", json={}, headers=headers)
            assert merged.status_code == 200, merged.text
            return entity_id

        yield SimpleNamespace(client=client, reviewer=headers, add=add)
    get_settings.cache_clear()


@pytest.fixture
def unreachable_kanjibase(api, monkeypatch):
    from app.services import kanjibase_words
    from app.services.library_sync import KanjiBaseClient

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    down = httpx.AsyncClient(transport=httpx.MockTransport(refuse))
    monkeypatch.setattr(kanjibase_words, "client_for", lambda settings, **_: KanjiBaseClient("http://kb", client=down))
