"""The teacher sets which languages homework allows; a student switches among them.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

#: surface, reading, meanings: three words in Czech, two of them in Croatian.
WORDS = [
    ("山", "やま", {"cs": "hora", "hr": "planina"}),
    ("川", "かわ", {"cs": "řeka", "hr": "rijeka"}),
    ("空", "そら", {"cs": "obloha"}),
]


@pytest.fixture
async def api(monkeypatch):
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


async def _register(api: httpx.AsyncClient, role: str) -> dict:
    response = await api.post(
        "/auth/register",
        json={"username": f"{role}_{uuid.uuid4().hex[:8]}", "password": "password123", "role": role},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
async def course(api):
    """A library course in Czech and, partly, Croatian; the ids of its words by surface."""
    from sqlalchemy import delete, select

    from app.db import models
    from app.db.session import session_scope

    slug = f"homework-language-{uuid.uuid4().hex[:8]}"
    ids: dict[str, str] = {}
    async with session_scope() as session:
        deck = models.Deck(
            slug=slug, title="Kurz", titles={"cs": "Kurz", "hr": "Tečaj"}, kind=models.DeckKind.library,
            coverage=[{"language": "cs", "percent": 100}, {"language": "hr", "percent": 67}],
        )
        session.add(deck)
        await session.flush()
        for position, (surface, reading, meanings) in enumerate(WORDS):
            kanji = await session.scalar(select(models.Kanji).where(models.Kanji.character == surface))
            if kanji is None:
                kanji = models.Kanji(character=surface)
                session.add(kanji)
                await session.flush()
            entry = models.DeckKanji(deck_id=deck.id, kanji_id=kanji.id, position=position)
            session.add(entry)
            await session.flush()
            word = models.VocabItem(
                deck_kanji_id=entry.id, position=0, tango_raw=surface, surface=surface, reading=reading,
                imi=meanings["cs"], meanings=meanings, segments=[{"text": surface, "ruby": reading}],
            )
            session.add(word)
            await session.flush()
            ids[surface] = str(word.id)
    yield {"slug": slug, "ids": ids}
    async with session_scope() as session:
        await session.execute(delete(models.Deck).where(models.Deck.slug == slug))


@pytest.fixture
async def classroom(api):
    teacher, student = await _register(api, "teacher"), await _register(api, "student")
    room = (await api.post("/classrooms", json={"name": "Class"}, headers=teacher)).json()
    joined = await api.post("/classrooms/join", json={"join_code": room["join_code"]}, headers=student)
    assert joined.status_code == 200, joined.text
    return {"id": room["id"], "teacher": teacher, "student": student}


async def _set(api, classroom, course, **fields) -> httpx.Response:
    return await api.post(
        "/assignments",
        json={
            "title": "Homework", "kind": "deck_practice", "classroom_ids": [classroom["id"]],
            "deck_id": course["slug"], "mode": "tango_to_reading", "question_count": 10, **fields,
        },
        headers=classroom["teacher"],
    )


async def _hand_in(api, classroom, course, homework: dict, language: str | None, surfaces: str) -> dict:
    readings = {surface: reading for surface, reading, _ in WORDS}
    # A moment ahead (the server allows for clock skew), so it is after the homework was set.
    now = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "deck_id": course["slug"],
        "mode": "tango_to_reading", "assignment_id": homework["id"], "meaning_language": language,
        "started_at": now, "completed_at": now,
        "answers": [{"vocab_id": course["ids"][s], "text": readings[s]} for s in surfaces],
    }
    response = await api.post("/sync", json={"operations": [operation]}, headers=classroom["student"])
    assert response.status_code == 200, response.text
    return response.json()["results"][0]


async def test_the_allowed_languages_reach_the_student(api, course, classroom):
    created = await _set(api, classroom, course, meaning_languages=["hr", "cs"])
    assert created.status_code == 201, created.text
    [seen] = (await api.get("/assignments", headers=classroom["student"])).json()["assignments"]
    assert seen["meaning_languages"] == ["cs", "hr"]
    assert seen["deck_titles"]["hr"] == "Tečaj"
    detail = (await api.get(f"/decks/{course['slug']}", headers=classroom["student"])).json()
    assert detail["languages"] == ["cs", "hr"]


async def test_only_the_course_language_is_allowed_unless_the_teacher_says_so(api, course, classroom):
    homework = (await _set(api, classroom, course)).json()
    assert homework["meaning_languages"] == ["cs"]
    result = await _hand_in(api, classroom, course, homework, "hr", "山川")
    assert result["status"] == "rejected" and "language" in result["reason"], result
    assert (await _hand_in(api, classroom, course, homework, "cs", "山川空"))["status"] == "applied"


async def test_homework_follows_the_language_of_its_classes(api, course, classroom):
    teacher = classroom["teacher"]
    made = await api.post("/classrooms", json={"name": "Croatian", "meaning_language": "hr"}, headers=teacher)
    assert made.status_code == 201 and made.json()["meaning_language"] == "hr", made.text
    croatian = {**classroom, "id": made.json()["id"]}

    homework = (await _set(api, croatian, course)).json()
    assert homework["meaning_languages"] == ["hr"]
    # For two classes, both languages; the class without one follows the course.
    both = await _set(api, croatian, course, classroom_ids=[classroom["id"], croatian["id"]])
    assert both.json()["meaning_languages"] == ["cs", "hr"]
    # The teacher's own choice wins.
    chosen = await _set(api, croatian, course, meaning_languages=["cs"])
    assert chosen.json()["meaning_languages"] == ["cs"]

    # Another language for the class leaves what is set alone, and one the
    # course does not have falls back to the course's.
    changed = await api.patch(f"/classrooms/{croatian['id']}", json={"meaning_language": "en"}, headers=teacher)
    assert changed.json()["meaning_language"] == "en"
    kept = (await api.get(f"/assignments/{homework['id']}", headers=teacher)).json()
    assert kept["meaning_languages"] == ["hr"]
    assert (await _set(api, croatian, course)).json()["meaning_languages"] == ["cs"]
    renamed = await api.patch(f"/classrooms/{croatian['id']}", json={"name": "Renamed"}, headers=teacher)
    assert renamed.json()["meaning_language"] == "en"


async def test_changing_the_languages(api, course, classroom):
    homework = (await _set(api, classroom, course, meaning_languages=["hr"])).json()
    url = f"/assignments/{homework['id']}"
    renamed = await api.patch(url, json={"title": "Renamed"}, headers=classroom["teacher"])
    assert renamed.json()["meaning_languages"] == ["hr"]
    exercise = {"kind": "deck_practice", "deck_id": course["slug"], "mode": "tango_to_reading"}
    changed = await api.patch(url, json={**exercise, "meaning_languages": ["cs", "hr"]}, headers=classroom["teacher"])
    assert changed.json()["meaning_languages"] == ["cs", "hr"]
    cleared = await api.patch(url, json=exercise, headers=classroom["teacher"])
    assert cleared.json()["meaning_languages"] == ["cs"]


async def test_a_language_the_course_does_not_have_is_refused(api, course, classroom):
    refused = await _set(api, classroom, course, meaning_languages=["cs", "de"])
    assert refused.status_code == 400, refused.text
    assert (await _set(api, classroom, course, meaning_languages=[])).status_code == 422


async def test_a_student_may_switch_to_an_allowed_language(api, course, classroom):
    homework = (await _set(api, classroom, course, meaning_languages=["cs", "hr"])).json()
    result = await _hand_in(api, classroom, course, homework, "hr", "山川")
    assert (result["status"], result["score"]) == ("applied", 2.0), result


async def test_the_whole_paper_is_needed_in_the_language_used(api, course, classroom):
    homework = (await _set(api, classroom, course, meaning_languages=["cs", "hr"])).json()
    assert (await _hand_in(api, classroom, course, homework, "cs", "山川"))["status"] == "rejected"
    assert (await _hand_in(api, classroom, course, homework, "hr", "山"))["status"] == "rejected"
    assert (await _hand_in(api, classroom, course, homework, "cs", "山川空"))["status"] == "applied"


async def test_an_attempt_the_server_runs_keeps_to_what_the_teacher_set(api, course, classroom):
    allowed = {"mode": "tango_to_imi", "meaning_languages": ["hr"]}
    homework = (await _set(api, classroom, course, **allowed)).json()
    started = await api.post(f"/assignments/{homework['id']}/attempts", headers=classroom["student"])
    assert started.status_code == 201, started.text
    questions = started.json()["questions"]
    assert {q["prompt"]["surface"] for q in questions} == {"山", "川"}
    assert {o["text"] for q in questions for o in q["options"]} == {"planina", "rijeka"}

    # No word has this tag, so there is nothing to ask rather than the whole deck.
    tagged = (await _set(api, classroom, course, labels=["no-such-tag"])).json()
    refused = await api.post(f"/assignments/{tagged['id']}/attempts", headers=classroom["student"])
    assert refused.status_code == 400, refused.text


async def test_homework_from_before_the_choice_allows_any_language_of_its_deck(api, course, classroom):
    from sqlalchemy import update

    from app.db import models
    from app.db.session import session_scope

    homework = (await _set(api, classroom, course)).json()
    async with session_scope() as session:
        await session.execute(
            update(models.Assignment)
            .where(models.Assignment.id == uuid.UUID(homework["id"]))
            .values(meaning_languages=None)
        )
    assert (await _hand_in(api, classroom, course, homework, "xx", "山川"))["status"] == "rejected"
    assert (await _hand_in(api, classroom, course, homework, "hr", "山川"))["status"] == "applied"


async def test_a_language_the_deck_is_not_kept_in_cannot_shorten_the_paper(api, course, classroom):
    """Words of the teacher's own have a meaning in any language, so in a made-up
    one they alone would be the whole paper."""
    own = await api.post(
        "/decks/import",
        json={
            "slug": "own", "title": "Own",
            "entries": [{"kanji": "火", "onyomi": [], "kunyomi": [], "vocab": [{"tango": "火<ひ>", "imi": "oheň"}]}],
        },
        headers=classroom["teacher"],
    )
    assert own.status_code == 201, own.text
    own_id = own.json()["deck"]["id"]
    mixed = await api.post(
        "/decks/custom",
        json={"title": "Mixed", "sources": [
            {"deck_id": course["slug"], "kanji": ["山", "川", "空"]}, {"deck_id": own_id, "kanji": ["火"]},
        ]},
        headers=classroom["teacher"],
    )
    assert mixed.status_code == 201, mixed.text
    deck_id = mixed.json()["deck"]["id"]
    shared = await api.put(f"/classrooms/{classroom['id']}/decks/{deck_id}", headers=classroom["teacher"])
    assert shared.status_code == 204, shared.text
    detail = (await api.get(f"/decks/{deck_id}", headers=classroom["student"])).json()
    assert detail["languages"] == ["cs", "hr"]
    fire = next(w["id"] for e in detail["entries"] for w in e["vocab"] if w["surface"] == "火")

    homework = (await _set(api, classroom, {"slug": deck_id})).json()
    now = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "deck_id": deck_id,
        "mode": "tango_to_reading", "assignment_id": homework["id"], "meaning_language": "xx",
        "started_at": now, "completed_at": now, "answers": [{"vocab_id": fire, "text": "ひ"}],
    }
    response = await api.post("/sync", json={"operations": [operation]}, headers=classroom["student"])
    result = response.json()["results"][0]
    assert result["status"] == "rejected" and "language" in result["reason"], result
