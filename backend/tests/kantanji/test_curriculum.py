"""A class's curriculum: what opens when, to whom, and who plans it.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

LESSONS = {str(n): [(kanji, "よ", f"m{n}")] for n, kanji in enumerate("山川空火水", start=1)}


def _in(**delta) -> str:
    return (datetime.now(timezone.utc) + timedelta(**delta)).isoformat()


def _when(moment: str) -> datetime:
    return datetime.fromisoformat(moment)


async def _test(api, auth: dict, room_ids: list[str], **fields) -> dict:
    payload = {
        "title": "Paper", "classroom_ids": room_ids, "results_shown": "after_submit",
        "questions": [{"answer_type": "text", "prompt": "secret question", "expected_text": "x"}], **fields,
    }
    return await api.post("/tests", json=payload, headers=auth)


async def _homework(api, auth: dict, room_ids: list[str], **fields):
    return await api.post("/assignments", json={"classroom_ids": room_ids, "title": "Work", **fields}, headers=auth)


async def _curriculum(api, room: dict, who: str = "teacher") -> dict:
    response = await api.get(f"/classrooms/{room['id']}/curriculum", headers=room[who])
    assert response.status_code == 200, response.text
    return response.json()


async def _set_opening(unit_id: str, opening: str, opens_at: datetime | None = None) -> None:
    """As if time had passed, without waiting for it."""
    from sqlalchemy import update

    from app.db import models
    from app.db.session import session_scope

    async with session_scope() as session:
        await session.execute(
            update(models.ClassUnit)
            .where(models.ClassUnit.id == uuid.UUID(unit_id))
            .values(opening=opening, opens_at=opens_at)
        )


@pytest.fixture
async def locked(api, classroom, course, plan):
    """A class whose only unit opens tomorrow, with one of everything in it."""
    deck = await course(LESSONS)
    [unit] = (await plan(classroom, {"title": "Next week", "opening": "at", "opens_at": _in(days=1)}))["units"]
    teacher, room = classroom["teacher"], [classroom["id"]]
    test = await _test(api, teacher, room, unit_id=unit["id"])
    assert test.status_code == 201, test.text
    practice = await _homework(
        api, teacher, room, kind="deck_practice", deck_id=deck["slug"], mode="tango_to_reading",
        question_count=5, unit_id=unit["id"],
    )
    assert practice.status_code == 201, practice.text
    sat = await _homework(api, teacher, room, kind="test", test_id=test.json()["id"], unit_id=unit["id"])
    assert sat.status_code == 201, sat.text
    items = [
        {"kind": "lessons", "deck_id": deck["slug"], "lesson_keys": ["1"]},
        {"kind": "homework", "assignment_id": practice.json()["id"]},
        {"kind": "homework", "assignment_id": sat.json()["id"]},
        {"kind": "test", "test_id": test.json()["id"]},
        {"kind": "note", "title": "Read", "text": "secret page 24", "url": "https://example.org/24"},
    ]
    unit_input = {"title": "Next week", "opening": "at", "opens_at": unit["opens_at"], "items": items}
    path = f"/classrooms/{classroom['id']}/units/{unit['id']}"
    saved = await api.put(path, json=unit_input, headers=teacher)
    assert saved.status_code == 200, saved.text
    return {
        **classroom, "unit": unit["id"], "path": path, "input": unit_input, "deck": deck,
        "test": test.json()["id"], "practice": practice.json()["id"], "sat": sat.json()["id"],
    }


async def test_a_unit_not_open_yet_tells_a_student_its_title_and_date_and_nothing_else(api, locked):
    student = locked["student"]
    [unit] = (await _curriculum(api, locked, "student"))["units"]
    assert (unit["title"], unit["is_open"], unit["items"]) == ("Next week", False, [])
    assert unit["opens_at"] is not None

    assert (await api.get("/assignments", headers=student)).json()["assignments"] == []
    assert (await api.get("/tests/available", headers=student)).json() == []
    for homework in (locked["practice"], locked["sat"]):
        assert (await api.get(f"/assignments/{homework}", headers=student)).status_code == 404
        assert (await api.get(f"/assignments/{homework}/my-results", headers=student)).status_code == 404
        assert (await api.post(f"/assignments/{homework}/attempts", headers=student)).status_code == 404
    assert (await api.get(f"/tests/{locked['test']}", headers=student)).status_code == 404
    assert (await api.get(f"/tests/{locked['test']}/my-results", headers=student)).status_code == 404
    assert (await api.post(f"/tests/{locked['test']}/attempts", headers=student)).status_code == 404
    [room] = (await api.get("/classrooms", headers=student)).json()["classrooms"]
    assert (room["studies"], room["current"], room["unit_title"]) == ([], [], None)

    # Its teacher sees it all.
    [unit] = (await _curriculum(api, locked))["units"]
    assert [item["kind"] for item in unit["items"]] == ["lessons", "homework", "homework", "test", "note"]
    assert len((await api.get("/assignments", headers=locked["teacher"])).json()["assignments"]) == 2


async def test_it_opens_by_itself_when_its_time_comes(api, locked):
    await _set_opening(locked["unit"], "at", datetime.now(timezone.utc) - timedelta(seconds=1))
    student = locked["student"]
    [unit] = (await _curriculum(api, locked, "student"))["units"]
    assert (unit["is_open"], unit["is_current"], len(unit["items"])) == (True, True, 5)
    assert len((await api.get("/assignments", headers=student)).json()["assignments"]) == 2
    assert len((await api.get("/tests/available", headers=student)).json()) == 1
    for path in (f"/assignments/{locked['practice']}", f"/assignments/{locked['sat']}", f"/tests/{locked['test']}"):
        started = await api.post(f"{path}/attempts", headers=student)
        assert started.status_code == 201, started.text


async def test_work_done_before_its_unit_was_closed_again_is_still_filed(api, locked):
    now = datetime.now(timezone.utc).isoformat()
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "deck_id": locked["deck"]["slug"],
        "mode": "tango_to_reading", "assignment_id": locked["practice"], "started_at": now, "completed_at": now,
        "meaning_language": "cs",
        "answers": [{"vocab_id": word, "text": "よ"} for word in locked["deck"]["words"].values()],
    }
    response = await api.post("/sync", json={"operations": [operation]}, headers=locked["student"])
    assert response.json()["results"][0]["status"] == "applied", response.text


async def test_in_two_classes_the_one_that_got_there_first_counts(api, locked, plan):
    """The same homework, locked in one class of the student's and set in another."""
    teacher, student = locked["teacher"], locked["student"]
    other = (await api.post("/classrooms", json={"name": "Faster"}, headers=teacher)).json()
    await api.post("/classrooms/join", json={"join_code": other["join_code"]}, headers=student)
    for path, body in (
        (f"/assignments/{locked['practice']}", {"classroom_ids": [locked["id"], other["id"]]}),
        (f"/tests/{locked['test']}", {"classroom_ids": [locked["id"], other["id"]]}),
    ):
        changed = await api.patch(path, json=body, headers=teacher)
        assert changed.status_code == 200, changed.text

    [homework] = (await api.get("/assignments", headers=student)).json()["assignments"]
    # Not said to be the other class's too, which would show it there.
    assert (homework["id"], homework["classroom_ids"]) == (locked["practice"], [other["id"]])
    [test] = (await api.get("/tests/available", headers=student)).json()
    assert test["classroom_ids"] == [other["id"]]
    in_locked = await api.get("/assignments", params={"classroom_id": locked["id"]}, headers=student)
    assert in_locked.json()["assignments"] == []


async def test_only_the_teacher_of_the_class_plans_it(api, locked, register):
    stranger = await register("teacher")
    path = f"/classrooms/{locked['id']}"
    calls = [
        ("POST", f"{path}/units", {"title": "x"}),
        ("PUT", locked["path"], {"title": "x"}),
        ("DELETE", locked["path"], None),
        ("PUT", f"{path}/units/order", {"unit_ids": [locked["unit"]]}),
        ("POST", f"{path}/units/open", None),
        ("POST", f"{locked['path']}/move", {"days": 7, "time_zone": "UTC"}),
        ("POST", f"{path}/units/build", {"deck_id": locked["deck"]["slug"]}),
    ]
    for method, url, body in calls:
        for auth, code in ((locked["student"], 403), (stranger, 404)):
            response = await api.request(method, url, json=body, headers=auth)
            assert response.status_code == code, (method, url, response.text)
    assert (await api.get(f"{path}/curriculum", headers=stranger)).status_code == 404
    [unit] = (await _curriculum(api, locked))["units"]
    assert (unit["title"], unit["is_open"]) == ("Next week", False)


async def test_a_unit_cannot_be_reached_through_another_class_of_the_teachers(api, locked):
    other = (await api.post("/classrooms", json={"name": "Other"}, headers=locked["teacher"])).json()
    url = f"/classrooms/{other['id']}/units/{locked['unit']}"
    assert (await api.put(url, json={"title": "x"}, headers=locked["teacher"])).status_code == 404
    foreign = await api.post(
        f"/classrooms/{other['id']}/units",
        json={"title": "x", "items": [{"kind": "test", "test_id": locked["test"]}]},
        headers=locked["teacher"],
    )
    assert foreign.status_code == 400
    wrong_unit = await _test(api, locked["teacher"], [other["id"]], unit_id=locked["unit"])
    assert wrong_unit.status_code == 404


async def test_deleting_a_unit_asks_what_becomes_of_its_work(api, locked):
    teacher = locked["teacher"]
    assert (await api.delete(locked["path"], headers=teacher)).status_code == 400
    kept = await api.delete(locked["path"], params={"work": "keep"}, headers=teacher)
    assert kept.status_code == 200 and kept.json()["units"] == []
    # Outside the curriculum it is set like any other.
    assert len((await api.get("/assignments", headers=locked["student"])).json()["assignments"]) == 2


async def test_deleting_a_units_work_leaves_what_other_classes_have(api, locked):
    teacher = locked["teacher"]
    other = (await api.post("/classrooms", json={"name": "Other"}, headers=teacher)).json()
    both = {"classroom_ids": [locked["id"], other["id"]]}
    assert (await api.patch(f"/assignments/{locked['practice']}", json=both, headers=teacher)).status_code == 200
    gone = await api.delete(locked["path"], params={"work": "delete"}, headers=teacher)
    assert gone.status_code == 200, gone.text
    [left] = (await api.get("/assignments", headers=teacher)).json()["assignments"]
    assert (left["id"], left["classroom_ids"]) == (locked["practice"], [other["id"]])
    assert (await api.get("/tests", headers=teacher)).json() == []


async def test_work_taken_off_a_class_leaves_its_unit(api, locked):
    teacher = locked["teacher"]
    other = (await api.post("/classrooms", json={"name": "Other"}, headers=teacher)).json()
    for path in (f"/assignments/{locked['practice']}", f"/tests/{locked['test']}"):
        moved = await api.patch(path, json={"classroom_ids": [other["id"]]}, headers=teacher)
        assert moved.status_code == 200, moved.text
    [unit] = (await _curriculum(api, locked))["units"]
    assert [item["assignment_id"] for item in unit["items"] if item["kind"] != "lessons"] == [locked["sat"], None]


async def test_work_put_into_another_unit_moves_there(api, locked):
    made = await api.post(
        f"/classrooms/{locked['id']}/units",
        json={"title": "Two", "items": [{"kind": "test", "test_id": locked["test"]}]},
        headers=locked["teacher"],
    )
    first, second = made.json()["units"]
    assert "test" not in [item["kind"] for item in first["items"]]
    assert [item["kind"] for item in second["items"]] == ["test"]


async def test_answers_shown_on_closing_need_a_deadline_before_the_unit_opens(api, classroom, plan):
    teacher, room = classroom["teacher"], [classroom["id"]]
    note = {"kind": "note", "text": "Not dated either"}
    unit, _ = (await plan(classroom, {"opening": "later"}, {"opening": "later", "items": [note]}))["units"]
    assert (await _test(api, teacher, room, results_shown="on_close")).status_code == 400
    test = await _test(api, teacher, room, results_shown="on_close", unit_id=unit["id"])
    assert test.status_code == 201, test.text
    homework = await _homework(api, teacher, room, kind="test", test_id=test.json()["id"], unit_id=unit["id"])
    assert homework.status_code == 201, homework.text

    path = f"/classrooms/{classroom['id']}"
    now_open = {
        "title": "Unit", "opening": "now",
        "items": [
            {"kind": "test", "test_id": test.json()["id"]},
            {"kind": "homework", "assignment_id": homework.json()["id"]},
        ],
    }
    for method, url, body in (
        ("PUT", f"{path}/units/{unit['id']}", now_open),
        ("POST", f"{path}/units/open", None),
        ("DELETE", f"{path}/units/{unit['id']}?work=keep", None),
    ):
        refused = await api.request(method, url, json=body, headers=teacher)
        assert refused.status_code == 400 and "no deadline" in refused.text, (method, url, refused.text)
    still, _ = (await _curriculum(api, classroom))["units"]
    assert still["opening"] == "later"

    for work in (f"/tests/{test.json()['id']}", f"/assignments/{homework.json()['id']}"):
        dated = await api.patch(work, json={"due_at": _in(days=9)}, headers=teacher)
        assert dated.status_code == 200, dated.text
    opened = await api.put(f"{path}/units/{unit['id']}", json=now_open, headers=teacher)
    assert opened.status_code == 200, opened.text
    assert (await api.patch(work, json={"clear_due_at": True}, headers=teacher)).status_code == 400


async def test_units_from_a_course(api, classroom, course):
    deck = await course(LESSONS)
    path = f"/classrooms/{classroom['id']}/units/build"
    # Friday noon before summer time starts in Prague, on Sunday 28 March 2027.
    built = await api.post(
        path,
        json={
            "deck_id": deck["slug"], "lessons_per_unit": 2, "opening": "at", "weekdays": [0, 4],
            "first_at": "2027-03-26T11:00:00Z", "time_zone": "Europe/Prague",
        },
        headers=classroom["teacher"],
    )
    assert built.status_code == 201, built.text
    units = built.json()["units"]
    assert [unit["title"] for unit in units] == ["Lesson 1 – Lesson 2", "Lesson 3 – Lesson 4", "Lesson 5"]
    assert [unit["items"][0]["lesson_keys"] for unit in units] == [["1", "2"], ["3", "4"], ["5"]]
    assert [_when(unit["opens_at"]) for unit in units] == [
        _when("2027-03-26T11:00:00Z"), _when("2027-03-29T10:00:00Z"), _when("2027-04-02T10:00:00Z")
    ]
    odd = await api.post(
        path,
        json={"deck_id": deck["slug"], "opening": "at", "first_at": "2027-03-26T11:00:00Z", "time_zone": "Mars/Base"},
        headers=classroom["teacher"],
    )
    assert odd.status_code == 400


async def test_moving_a_unit_moves_the_later_ones_and_their_dates(api, classroom, plan):
    teacher = classroom["teacher"]
    past, soon, later = _in(days=-1), _in(days=3), _in(days=10)
    units = (
        await plan(
            classroom,
            {"title": "open", "opening": "at", "opens_at": past},
            {"title": "soon", "opening": "at", "opens_at": soon},
            {"title": "someday", "opening": "later"},
            {"title": "later", "opening": "at", "opens_at": later},
        )
    )["units"]
    due = _in(days=5)
    test = await _test(api, teacher, [classroom["id"]], unit_id=units[1]["id"], available_from=soon, due_at=due)
    assert test.status_code == 201, test.text
    other = (await api.post("/classrooms", json={"name": "Other"}, headers=teacher)).json()
    shared = await _test(api, teacher, [classroom["id"], other["id"]], unit_id=units[3]["id"], due_at=due)

    path = f"/classrooms/{classroom['id']}/units"
    moved = await api.post(
        f"{path}/{units[0]['id']}/move", json={"days": 7, "time_zone": "UTC"}, headers=teacher
    )
    assert moved.status_code == 200, moved.text
    week = timedelta(days=7)
    assert [unit["opens_at"] and _when(unit["opens_at"]) for unit in moved.json()["units"]] == [
        _when(past), _when(soon) + week, None, _when(later) + week
    ]
    seen = {item["id"]: item for item in (await api.get("/tests", headers=teacher)).json()}
    mine = seen[test.json()["id"]]
    assert (_when(mine["available_from"]), _when(mine["due_at"])) == (_when(soon) + week, _when(due) + week)
    assert _when(seen[shared.json()["id"]]["due_at"]) == _when(due)


async def test_a_changed_unit_is_kept_as_changed(api, classroom, plan):
    [unit] = (await plan(classroom, {"title": "Old", "items": [{"kind": "note", "text": "old"}]}))["units"]
    opens_at = _in(days=2)
    saved = await api.put(
        f"/classrooms/{classroom['id']}/units/{unit['id']}",
        json={"title": "New", "opening": "at", "opens_at": opens_at, "items": [{"kind": "note", "text": "new"}]},
        headers=classroom["teacher"],
    )
    [seen] = (await _curriculum(api, classroom))["units"]
    assert saved.json()["units"] == [seen]
    assert (seen["title"], _when(seen["opens_at"]), seen["items"][0]["text"]) == ("New", _when(opens_at), "new")


async def test_reordering_needs_every_unit(api, classroom, plan):
    ids = [unit["id"] for unit in (await plan(classroom, {"title": "a"}, {"title": "b"}))["units"]]
    path = f"/classrooms/{classroom['id']}/units/order"
    turned = await api.put(path, json={"unit_ids": ids[::-1]}, headers=classroom["teacher"])
    assert [unit["title"] for unit in turned.json()["units"]] == ["b", "a"]
    assert (await api.put(path, json={"unit_ids": ids[:1]}, headers=classroom["teacher"])).status_code == 400


@pytest.mark.parametrize("url", ["javascript:alert(1)", "data:text/html,x", " JavaScript:x", "/relative"])
async def test_a_note_links_only_to_the_web(api, classroom, url):
    response = await api.post(
        f"/classrooms/{classroom['id']}/units",
        json={"title": "x", "items": [{"kind": "note", "text": "t", "url": url}]},
        headers=classroom["teacher"],
    )
    assert response.status_code == 422
