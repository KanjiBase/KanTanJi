"""What opens only once something else is done, and changing a plan step by step.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from tests.kantanji.conftest import exercise

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

LESSONS = {"1": [("山", "やま", "hora"), ("川", "かわ", "řeka")], "2": [("花", "はな", "květina")]}


def _in(**delta) -> str:
    return (datetime.now(timezone.utc) + timedelta(**delta)).isoformat()


async def _ok(api, method: str, path: str, auth: dict, body: dict | None = None) -> dict:
    response = await api.request(method, path, json=body, headers=auth)
    assert response.status_code < 300, response.text
    return response.json()


async def _units(api, room: dict, who: str = "student") -> list[dict]:
    return (await _ok(api, "GET", f"/classrooms/{room['id']}/curriculum", room[who]))["units"]


async def _answer(api, auth: dict, deck: dict, answers: dict[str, str], assignment: str | None = None) -> None:
    now = datetime.now(timezone.utc).isoformat()
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "deck_id": deck["slug"],
        "mode": "tango_to_reading", "assignment_id": assignment, "started_at": now, "completed_at": now,
        "meaning_language": "cs",
        "answers": [{"vocab_id": deck["words"][word], "text": text} for word, text in answers.items()],
        "lesson_keys": ["1"] if assignment else None,
    }
    [result] = (await _ok(api, "POST", "/sync", auth, {"operations": [operation]}))["results"]
    assert result["status"] == "applied", result


@pytest.fixture
async def chained(api, classroom, course, plan):
    """An exercise, homework waiting for it, a test waiting for the homework,
    and a second unit waiting for the first."""
    teacher = classroom["teacher"]
    deck = await course(LESSONS)
    [unit] = (await plan(classroom, {"title": "One", "items": [exercise(deck["slug"], lesson_keys=["2"])]}))["units"]
    place = {"classroom_ids": [classroom["id"]], "unit_id": unit["id"]}
    homework = await _ok(api, "POST", "/assignments", teacher, {
        **place, "title": "Work", "kind": "deck_practice", "deck_id": deck["slug"], "mode": "tango_to_reading",
        "question_count": 2, "pass_rate": 1, "lesson_keys": ["1"],
    })
    test = await _ok(api, "POST", "/tests", teacher, {
        **place, "title": "Paper", "results_shown": "after_submit",
        "questions": [{"answer_type": "text", "prompt": "secret question", "expected_text": "x"}],
    })
    path = f"/classrooms/{classroom['id']}"
    [unit] = await _units(api, classroom, "teacher")
    first, work, paper = unit["items"]
    await _ok(api, "PUT", f"{path}/steps/{work['id']}", teacher, {
        "kind": "homework", "assignment_id": homework["id"], "after": [{"step_id": first["id"]}],
    })
    await _ok(api, "PUT", f"{path}/steps/{paper['id']}", teacher, {
        "kind": "test", "test_id": test["id"], "after": [{"step_id": work["id"]}],
    })
    await _ok(api, "POST", f"{path}/units", teacher, {
        "title": "Two", "after": [{"unit_id": unit["id"]}],
        "items": [{"kind": "note", "title": "hidden note"}, exercise(deck["slug"], characters=["山"])],
    })
    return {
        **classroom, "path": path, "deck": deck, "homework": homework["id"], "test": test["id"],
        "steps": [first["id"], work["id"], paper["id"]], "unit": unit["id"],
    }


async def _reachable(api, room: dict) -> list[bool]:
    """Whether its student gets at the homework and the test, by every way there is."""
    student = room["student"]
    found = []
    for listing, one in (("/assignments", room["homework"]), ("/tests/available", room["test"])):
        answer = await _ok(api, "GET", listing, student)
        listed = one in {item["id"] for item in (answer if isinstance(answer, list) else answer["assignments"])}
        read = (await api.get(f"/{listing.split('/')[1]}/{one}", headers=student)).status_code == 200
        assert listed == read, listing
        found.append(listed)
    start = await api.post(f"/tests/{room['test']}/attempts", headers=student)
    assert (start.status_code < 300) == found[1], start.text
    return found


async def test_steps_open_one_after_another_and_say_what_they_wait_for(api, chained):
    student, deck = chained["student"], chained["deck"]
    one, two = await _units(api, chained)
    first, work, paper = one["items"]
    assert [step["is_open"] for step in one["items"]] == [True, False, False]
    assert (work["title"], work["assignment_id"], work["due_at"]) == ("Work", None, None)
    assert [(c["step_id"], c["title"], c["kind"], c["met"]) for c in work["after"]] == [
        (first["id"], "Course", "exercise", False)
    ]
    assert (two["is_open"], two["items"], two["after"][0]["title"]) == (False, [], "One")
    assert await _reachable(api, chained) == [False, False]

    await _answer(api, student, deck, {"花": "はな"})
    assert await _reachable(api, chained) == [True, False]
    # Handed in but not passed is not finished.
    await _answer(api, student, deck, {"山": "x", "川": "かわ"}, chained["homework"])
    assert await _reachable(api, chained) == [True, False]
    await _answer(api, student, deck, {"山": "やま", "川": "かわ"}, chained["homework"])
    one, two = await _units(api, chained)
    assert [step["is_open"] for step in one["items"]] == [True, True, True]
    assert one["items"][2]["after"][0]["met"] is True
    assert two["is_open"] is False


async def test_handing_in_can_be_enough(api, chained):
    teacher, student, deck = chained["teacher"], chained["student"], chained["deck"]
    _, work, paper = chained["steps"]
    await _ok(api, "PUT", f"{chained['path']}/steps/{paper}", teacher, {
        "kind": "test", "test_id": chained["test"], "after": [{"step_id": work, "handed_in": True}],
    })
    await _answer(api, student, deck, {"花": "はな"})
    await _answer(api, student, deck, {"山": "x", "川": "x"}, chained["homework"])
    assert await _reachable(api, chained) == [True, True]


async def test_what_a_student_cannot_open_yet_is_not_studied(api, chained):
    [mine] = (await _ok(api, "GET", "/classrooms", chained["student"]))["classrooms"]
    assert (mine["studies"][0]["lesson_keys"], mine["studies"][0]["characters"], mine["unit_title"]) == (
        ["2"], None, "One"
    )
    [theirs] = (await _ok(api, "GET", "/classrooms", chained["teacher"]))["classrooms"]
    assert theirs["studies"][0]["characters"] == ["山"]


async def test_a_teacher_sees_everything_and_how_many_are_held_back(api, chained, register):
    joined = await register("student")
    code = (await _ok(api, "GET", chained["path"], chained["teacher"]))["join_code"]
    await _ok(api, "POST", "/classrooms/join", joined, {"join_code": code})
    await _answer(api, joined, chained["deck"], {"花": "はな"})
    one, two = await _units(api, chained, "teacher")
    assert [step["held_count"] for step in one["items"]] == [None, 1, 2]
    assert (two["is_open"], two["held_count"], len(two["items"])) == (True, 2, 2)
    assert {step["held_count"] for unit in await _units(api, chained) for step in unit["items"]} == {None}


async def test_only_what_comes_earlier_can_be_waited_for(api, chained):
    teacher, path = chained["teacher"], chained["path"]
    first, work, paper = chained["steps"]
    exercise_again = exercise(chained["deck"]["slug"], lesson_keys=["2"])
    later = await api.put(f"{path}/steps/{first}", json={**exercise_again, "after": [{"step_id": paper}]}, headers=teacher)
    own_unit = await api.put(
        f"{path}/steps/{first}", json={**exercise_again, "after": [{"unit_id": chained["unit"]}]}, headers=teacher
    )
    itself = await api.put(f"{path}/steps/{first}", json={**exercise_again, "after": [{"step_id": first}]}, headers=teacher)
    # A move that would do the same is refused too, and names both.
    moved = await api.put(
        f"{path}/steps/{work}/place", json={"unit_id": chained["unit"], "position": 2}, headers=teacher
    )
    units = [unit["id"] for unit in await _units(api, chained, "teacher")]
    turned = await api.put(f"{path}/units/order", json={"unit_ids": units[::-1]}, headers=teacher)
    for refused in (later, own_unit, itself, moved, turned):
        assert refused.status_code == 400 and "before it" in refused.text, refused.text
    assert "“Paper” waits for “Work”" in moved.text
    assert [step["id"] for step in (await _units(api, chained, "teacher"))[0]["items"]] == chained["steps"]


async def test_nothing_waits_for_a_note_or_for_another_class(api, chained):
    teacher, path = chained["teacher"], chained["path"]
    _, two = await _units(api, chained, "teacher")
    other = await _ok(api, "POST", "/classrooms", teacher, {"name": "Other"})
    note = {"kind": "note", "title": "x"}
    waiting = await api.post(
        f"{path}/units/{two['id']}/steps", json={**note, "after": [{"step_id": two["items"][0]["id"]}]}, headers=teacher
    )
    foreign = await api.post(
        f"/classrooms/{other['id']}/units",
        json={"title": "x", "after": [{"unit_id": chained["unit"]}]}, headers=teacher,
    )
    assert (waiting.status_code, foreign.status_code) == (400, 404)


async def test_what_is_waited_for_can_be_deleted_and_then_holds_nobody(api, chained):
    await _ok(api, "DELETE", f"{chained['path']}/steps/{chained['steps'][0]}", chained["teacher"])
    assert await _reachable(api, chained) == [True, False]


async def test_a_step_can_open_later_than_its_unit(api, classroom, plan):
    [unit] = (await plan(classroom, {"items": [
        {"kind": "note", "title": "Key", "settings": {"text": "secret"}, "opens_at": _in(days=1)},
        {"kind": "note", "title": "Past", "settings": {"text": "seen"}, "opens_at": _in(days=-1)},
    ]}))["units"]
    [seen] = await _units(api, classroom)
    waiting, past = seen["items"]
    assert (waiting["is_open"], waiting["title"], waiting["settings"]) == (False, "Key", {})
    assert (past["is_open"], past["settings"]) == (True, {"text": "seen"})
    mine = await _ok(api, "GET", f"/classrooms/{classroom['id']}/curriculum", classroom["student"])
    assert mine["next_opening_at"] == waiting["opens_at"]


async def test_steps_are_changed_moved_and_doubled_one_by_one(api, chained):
    teacher, path = chained["teacher"], chained["path"]
    first, work, paper = chained["steps"]
    _, two = await _units(api, chained, "teacher")
    note, last = (step["id"] for step in two["items"])
    await _ok(api, "PUT", f"{path}/steps/{note}", teacher, {"kind": "note", "title": "Changed"})
    await _ok(api, "PUT", f"{path}/steps/{note}/place", teacher, {"unit_id": chained["unit"], "position": 1})
    await _ok(api, "POST", f"{path}/steps/{work}/copy", teacher)
    one, two = await _units(api, chained, "teacher")
    ids = [step["id"] for step in one["items"]]
    assert (ids[:3], ids[4:], [step["id"] for step in two["items"]]) == ([first, note, work], [paper], [last])
    copy = one["items"][3]
    # Homework is doubled with it, and waits for the same.
    assert (copy["title"], copy["after"][0]["step_id"]) == ("Work", first)
    assert copy["assignment_id"] not in (None, chained["homework"])
    turned = await api.put(f"{path}/steps/{note}", json=exercise(chained["deck"]["slug"]), headers=teacher)
    assert turned.status_code == 400


async def test_only_the_classes_teacher_changes_steps(api, chained, register):
    path, stranger = chained["path"], await register("teacher")
    step = f"{path}/steps/{chained['steps'][0]}"
    body = exercise(chained["deck"]["slug"])
    for method, url, sent in (
        ("POST", f"{path}/units/{chained['unit']}/steps", body),
        ("PUT", step, body),
        ("PUT", f"{step}/place", {"unit_id": chained["unit"], "position": 0}),
        ("POST", f"{step}/copy", None),
        ("DELETE", step, None),
    ):
        for auth, code in ((chained["student"], 403), (stranger, 404)):
            response = await api.request(method, url, json=sent, headers=auth)
            assert response.status_code == code, (method, url, response.text)


async def test_a_copy_of_the_class_waits_for_its_own_steps(api, chained):
    teacher, path = chained["teacher"], chained["path"]
    dated = {"kind": "note", "title": "Later", "opens_at": "2030-01-01T09:00:00Z"}
    await _ok(api, "POST", f"{path}/units/{chained['unit']}/steps", teacher, dated)
    preview = await _ok(api, "POST", f"{path}/copy/preview", teacher, {"mode": "exact", "start": "2030-02-01"})
    [step] = [item for item in preview["work"] if item["kind"] == "step"]
    assert (step["title"], step["available_from"][:10]) == ("Later", "2030-02-01")
    made = await _ok(api, "POST", f"{path}/copy", teacher, {
        "name": "Next", "units": preview["units"], "work": preview["work"],
    })
    one, two = await _units(api, {**chained, "id": made["id"]}, "teacher")
    first, work, paper, later = one["items"]
    assert [step["after"] and step["after"][0]["step_id"] for step in one["items"]] == [[], first["id"], work["id"], []]
    assert (two["after"][0]["unit_id"], later["opens_at"][:10]) == (one["id"], "2030-02-01")
    assert not {step["id"] for step in one["items"]} & set(chained["steps"])
