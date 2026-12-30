"""Public classes: one for each course, for anyone, at their own pace.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

LESSONS = {
    "1": [("山", "やま", "hora"), ("川", "かわ", "řeka")],
    "2": [("花", "はな", "květina"), ("木", "き", "strom")],
    "3": [("水", "みず", "voda"), ("火", "ひ", "oheň")],
}
MEANING = {surface: meaning for taught in LESSONS.values() for surface, _, meaning in taught}
READING = {surface: reading for taught in LESSONS.values() for surface, reading, _ in taught}


async def _ok(api, method: str, path: str, auth: dict, body: dict | None = None) -> dict:
    response = await api.request(method, path, json=body, headers=auth)
    assert response.status_code < 300, response.text
    return response.json()


async def _sync(deck_id: uuid.UUID) -> None:
    from app.db import models
    from app.db.session import session_scope
    from app.services.public_classes import PublicClasses

    async with session_scope() as session:
        await PublicClasses.of(session).sync(await session.get(models.Deck, deck_id))


async def _change_course(deck_id: uuid.UUID, *, drop: str | None = None, rename: tuple[str, str] | None = None) -> None:
    from sqlalchemy import delete, update

    from app.db import models
    from app.db.session import session_scope

    lesson = models.DeckLesson
    async with session_scope() as session:
        if drop:
            await session.execute(delete(lesson).where(lesson.deck_id == deck_id, lesson.key == drop))
        if rename:
            await session.execute(
                update(lesson).where(lesson.deck_id == deck_id, lesson.key == rename[0]).values(name=rename[1])
            )


async def _make_admin(api, auth: dict) -> None:
    from sqlalchemy import update

    from app.db import models
    from app.db.session import session_scope

    user_id = uuid.UUID((await api.get("/auth/me", headers=auth)).json()["id"])
    async with session_scope() as session:
        await session.execute(update(models.User).where(models.User.id == user_id).values(role=models.UserRole.admin))


@pytest.fixture
async def public(api, course, register):
    """A course with three lessons, its public class, and a learner in it."""
    deck = await course(LESSONS)
    await _sync(deck["id"])
    student = await register("student")
    [room] = [one for one in (await _ok(api, "GET", "/classrooms/public", student))["classrooms"]
              if one["ordering"] and one["ordering"]["deck_id"] == deck["slug"]]
    await _ok(api, "POST", f"/classrooms/{room['id']}/enrol", student)
    return {"id": room["id"], "path": f"/classrooms/{room['id']}", "deck": deck, "student": student}


async def _units(api, room: dict, who: dict | None = None) -> list[dict]:
    return (await _ok(api, "GET", f"{room['path']}/curriculum", who or room["student"]))["units"]


async def _pass_checkpoint(api, room: dict, unit: dict, *, right: bool = True) -> None:
    """Hands in every part of the unit's checkpoint, all right or all wrong."""
    [checkpoint] = [step for step in unit["items"] if step["kind"] == "homework"]
    homework = await _ok(api, "GET", f"/assignments/{checkpoint['assignment_id']}", room["student"])
    for part in homework["parts"]:
        settings = part["settings"]
        words = [surface for key in settings["lesson_keys"] for surface, _, _ in LESSONS[key]]
        expected, field = (MEANING, "chosen_meaning") if settings["mode"] == "tango_to_imi" else (READING, "text")
        now = datetime.now(timezone.utc).isoformat()
        operation = {
            "op_id": str(uuid.uuid4()), "kind": "practice.finished", "deck_id": room["deck"]["slug"],
            "mode": settings["mode"], "assignment_id": homework["id"], "step_id": part["id"],
            "started_at": now, "completed_at": now, "meaning_language": "cs",
            "lesson_keys": settings["lesson_keys"],
            "answers": [
                {"vocab_id": room["deck"]["words"][word], field: expected[word] if right else "nope"}
                for word in words
            ],
        }
        [result] = (await _ok(api, "POST", "/sync", room["student"], {"operations": [operation]}))["results"]
        assert result["status"] == "applied", result


async def test_a_course_gets_one_public_class_made_of_its_lessons(api, public, register):
    units = await _units(api, public)
    assert [unit["title"] for unit in units] == ["Lesson 1", "Lesson 2", "Lesson 3"]
    first = units[0]
    assert [step["kind"] for step in first["items"]] == ["exercise", "exercise", "exercise", "homework"]
    assert [step["settings"]["mode"] for step in first["items"][:3]] == ["tango_to_imi", "tango_to_reading", "imi_to_tango"]
    assert first["items"][3]["title"].startswith("Checkpoint")
    assert [step["checkpoint"] for step in first["items"]] == [False, False, False, True]
    assert units[2]["items"] == [] and units[2]["before_start"] is False
    assert [[(c["title"], c["kind"]) for c in unit["after"]] for unit in units] == [
        [], [("Checkpoint: Lesson 1", "homework")], [("Checkpoint: Lesson 2", "homework")]
    ]

    await _sync(public["deck"]["id"])
    assert [unit["id"] for unit in await _units(api, public)] == [unit["id"] for unit in units]
    listed = [one for one in (await _ok(api, "GET", "/classrooms/public", await register("student")))["classrooms"]
              if one["id"] == public["id"]]
    assert [(one["unit_count"], one["member_count"], one["joined"]) for one in listed] == [(3, 1, False)]


async def test_anyone_enrols_without_a_code_and_nobody_sees_who_is_in_it(api, public, register):
    newcomer, teacher, admin = await register("student"), await register("teacher"), await register("teacher")
    await _make_admin(api, admin)
    room = await _ok(api, "POST", f"{public['path']}/enrol", newcomer)
    assert room["public"] is True and room["join_code"] is None
    again = await api.post(f"{public['path']}/enrol", headers=newcomer)
    assert again.status_code == 400
    assert (await _ok(api, "GET", "/classrooms/public", newcomer))["classrooms"][0]["joined"] in (True, False)

    detail = await _ok(api, "GET", public["path"], admin)
    assert detail["members"] == [] and detail["join_code"] is None and detail["member_count"] == 2
    assert (await api.get(public["path"], headers=teacher)).status_code == 404
    stats = await api.get("/stats", params={"classroom_id": public["id"]}, headers=admin)
    assert stats.status_code >= 400


async def test_only_admins_look_after_a_public_class_and_the_sync_keeps_what_they_add(api, public, register):
    teacher, admin = await register("teacher"), await register("teacher")
    await _make_admin(api, admin)
    note = {"title": "Kana first", "items": [{"kind": "note", "title": "Read the kana chart"}]}
    refused = await api.post(f"{public['path']}/units", json=note, headers=teacher)
    assert refused.status_code == 404
    await _ok(api, "POST", f"{public['path']}/units", admin, note)
    [first, *_] = await _units(api, public, admin)
    added = await _ok(api, "POST", f"{public['path']}/units/{first['id']}/steps", admin,
                      {"kind": "note", "title": "Mind the stroke order"})
    assert added["units"][0]["items"][-1]["title"] == "Mind the stroke order"

    await _change_course(public["deck"]["id"], drop="2", rename=("1", "Mountains"))
    await _sync(public["deck"]["id"])
    units = await _units(api, public, admin)
    assert [unit["title"] for unit in units] == ["Mountains", "Lesson 3", "Kana first"]
    assert units[0]["items"][-1]["title"] == "Mind the stroke order"
    # The third lesson now waits for the first one's checkpoint.
    assert units[1]["after"][0]["title"] == units[0]["items"][3]["title"]


async def test_the_next_unit_opens_once_the_checkpoint_is_passed(api, public):
    units = await _units(api, public)
    assert [unit["is_open"] for unit in units] == [True, False, False]
    room = await _ok(api, "GET", public["path"], public["student"])
    assert room["unit_title"] == "Lesson 1"

    await _pass_checkpoint(api, public, units[0], right=False)
    assert [unit["is_open"] for unit in await _units(api, public)] == [True, False, False]
    await _pass_checkpoint(api, public, units[0])
    assert [unit["is_open"] for unit in await _units(api, public)] == [True, True, False]
    room = await _ok(api, "GET", public["path"], public["student"])
    assert room["unit_title"] == "Lesson 2"
    assert [study["lesson_keys"] for study in room["current"]] == [["2"]]


async def test_a_learner_starts_where_they_choose_and_what_is_before_counts_as_known(api, public, classroom):
    units = await _units(api, public)
    room = await _ok(api, "PUT", f"{public['path']}/start", public["student"], {"unit_id": units[1]["id"]})
    assert room["start_unit_id"] == units[1]["id"]
    assert room["unit_title"] == "Lesson 2"
    assert [(study["lesson_keys"], study["before_start"]) for study in room["studies"]] == [
        (["2"], False), (["1"], True)
    ]
    units = await _units(api, public)
    assert [unit["is_open"] for unit in units] == [True, True, False]
    assert [unit["before_start"] for unit in units] == [True, False, False]

    back = await _ok(api, "PUT", f"{public['path']}/start", public["student"], {"unit_id": None})
    assert back["start_unit_id"] is None
    assert [unit["is_open"] for unit in await _units(api, public)] == [True, False, False]

    by_kanji = await _ok(api, "PUT", f"{public['path']}/start", public["student"], {"character": "水"})
    assert by_kanji["start_unit_id"] == units[2]["id"]
    from_first = await _ok(api, "PUT", f"{public['path']}/start", public["student"], {"character": "川"})
    assert from_first["start_unit_id"] is None
    unknown = await api.put(f"{public['path']}/start", json={"character": "犬"}, headers=public["student"])
    assert unknown.status_code == 400

    elsewhere = await api.put(f"{public['path']}/start", json={"unit_id": str(uuid.uuid4())}, headers=public["student"])
    assert elsewhere.status_code == 400
    teachers_class = await api.put(
        f"/classrooms/{classroom['id']}/start", json={"unit_id": None}, headers=classroom["student"]
    )
    assert teachers_class.status_code == 400


async def test_nobody_signs_in_as_the_curator(api):
    from app.services.curator import CURATOR_NAME, CURATOR_USERNAME, NO_PASSWORD

    for password in (NO_PASSWORD, CURATOR_NAME, "password123"):
        response = await api.post("/auth/login", json={"username": CURATOR_USERNAME, "password": password})
        assert response.status_code == 401


async def test_a_system_account_is_made_whatever_names_learners_took_first():
    from app.db import models
    from app.db.session import session_scope
    from app.repositories.user_repository import UserRepository

    system_id = uuid.uuid4()
    wanted = f"system {system_id.hex[:6]}"
    async with session_scope() as session:
        for squatted in (wanted, f"{wanted[:23]} {system_id.hex[:8]}"):
            session.add(models.User(username=squatted, display_name="x", password_hash="x"))
        await session.flush()
        await UserRepository(session).ensure_system_user(system_id, wanted, "System", "!")
        made = await session.get(models.User, system_id)
        assert made is not None and made.username.startswith(f"{wanted} ")


async def test_a_course_leaving_the_library_closes_its_class(api, public, register):
    from sqlalchemy import update

    from app.db import models
    from app.db.session import session_scope
    from app.services.public_classes import PublicClasses

    async with session_scope() as session:
        await session.execute(
            update(models.Deck).where(models.Deck.id == public["deck"]["id"]).values(archived_at=datetime.now(timezone.utc))
        )
        await PublicClasses.of(session).close_gone()
    newcomer = await register("student")
    assert public["id"] not in {one["id"] for one in (await _ok(api, "GET", "/classrooms/public", newcomer))["classrooms"]}
    assert (await api.post(f"{public['path']}/enrol", headers=newcomer)).status_code == 400
    assert (await _ok(api, "GET", public["path"], public["student"]))["archived"] is True
