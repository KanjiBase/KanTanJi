"""Copying a class for new students: what comes along, on which dates, and what never does.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

LESSONS = {"1": [("山", "やま", "hora")], "2": [("川", "かわ", "řeka")]}
PRAGUE = ZoneInfo("Europe/Prague")
#: Tuesday 9:00, a term ahead of now whatever day the tests run.
_soon = date.today() + timedelta(days=60)
FIRST = datetime.combine(_soon + timedelta(days=(1 - _soon.weekday()) % 7), datetime.min.time(), PRAGUE).replace(hour=9)
#: Half a year on, so summer time has begun or ended in between.
START = (FIRST + timedelta(days=183)).date()


def _day(days: int, hour: int = 9) -> str:
    return (FIRST + timedelta(days=days)).replace(hour=hour).isoformat()


def _local(moment: str | None) -> datetime | None:
    return datetime.fromisoformat(moment).astimezone(PRAGUE) if moment else None


async def _made(api, path: str, auth: dict, **body) -> dict:
    response = await api.post(path, json=body, headers=auth)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
async def term(api, classroom, course, own_deck, plan):
    """A class with two dated units and an open one, homework and tests in and out of them."""
    teacher, room = classroom["teacher"], [classroom["id"]]
    deck, own = await course(LESSONS), await own_deck(teacher)
    units = (
        await plan(
            classroom,
            {"title": "Always", "items": [{"kind": "note", "title": "Book", "text": "p. 1", "url": "https://example.org"}]},
            {"title": "One", "opening": "at", "opens_at": _day(0), "items": [{"kind": "lessons", "deck_id": deck["slug"], "lesson_keys": ["1"]}]},
            {"title": "Two", "opening": "at", "opens_at": _day(9), "items": [{"kind": "lessons", "deck_id": own}]},
        )
    )["units"]
    question = {
        "answer_type": "choice", "prompt": "山", "points": 2,
        "options": [{"text": "hora", "is_correct": True}, {"text": "řeka", "is_correct": False, "note": "川"}],
    }
    paper = {"questions": [question], "classroom_ids": room}
    template = await _made(api, "/tests", teacher, title="Paper", questions=[question], results_shown="on_close")
    inside = await _made(
        api, "/tests", teacher, title="In two", **paper, unit_id=units[2]["id"],
        available_from=_day(10), due_at=_day(12, 20), max_attempts=2,
    )
    loose = await _made(api, "/tests", teacher, title="Loose", **paper, results_shown="after_submit")
    sat = await _made(
        api, "/assignments", teacher, classroom_ids=room, title="Sit it", kind="test", test_id=template["id"],
        due_at=_day(5, 23), unit_id=units[1]["id"],
    )
    practice = await _made(
        api, "/assignments", teacher, classroom_ids=room, title="Read", instructions="Twice", kind="deck_practice",
        deck_id=deck["slug"], mode="tango_to_reading", question_count=2, lesson_keys=["1"], due_at=_day(8),
        meaning_languages=["cs"],
    )
    return {
        **classroom, "path": f"/classrooms/{classroom['id']}", "own": own, "template": template["id"],
        "inside": inside["id"], "loose": loose["id"], "sat": sat["id"], "practice": practice["id"],
    }


async def _preview(api, term: dict, **body) -> dict:
    response = await api.post(
        f"{term['path']}/copy/preview", json={"time_zone": "Europe/Prague", **body}, headers=term["teacher"]
    )
    assert response.status_code == 200, response.text
    return response.json()


def _as_is(plan: dict) -> dict:
    return {
        "units": [{key: unit[key] for key in ("id", "opening", "opens_at")} for unit in plan["units"]],
        "work": [{key: item[key] for key in ("id", "available_from", "due_at")} for item in plan["work"]],
    }


async def test_everything_moves_by_whole_weeks_and_keeps_its_time_of_day(api, term):
    plan = await _preview(api, term, start=START.isoformat())
    [always, one, two] = plan["units"]
    assert (always["opening"], always["opens_at"]) == ("now", None)
    new = _local(one["opens_at"])
    assert (new.weekday(), new.hour) == (1, 9)
    assert START <= new.date() < START + timedelta(days=7)
    weeks = new.date() - FIRST.date()
    for item in [*plan["work"], {"old_due_at": two["old_opens_at"], "due_at": two["opens_at"]}]:
        for old, moved in (("old_due_at", "due_at"), ("old_available_from", "available_from")):
            before, after = _local(item.get(old)), _local(item.get(moved))
            assert (before is None) == (after is None)
            if before:
                assert (after.date() - before.date(), after.time()) == (weeks, before.time())
    work = {item["title"]: item for item in plan["work"]}
    assert {title: item["needs_deadline"] for title, item in work.items()} == {
        "Sit it": True, "Read": False, "In two": True, "Loose": False
    }
    # Nothing is written before the teacher says so.
    assert len((await api.get("/classrooms", headers=term["teacher"])).json()["classrooms"]) == 1


async def test_fitting_moves_work_with_its_unit(api, term):
    end = START + timedelta(days=70)
    plan = await _preview(api, term, mode="fit", start=START.isoformat(), end=end.isoformat())
    [_, one, two] = plan["units"]
    assert _local(two["opens_at"]).weekday() == _local(two["old_opens_at"]).weekday()
    assert end - timedelta(days=7) < _local(two["opens_at"]).date() <= end
    work = {item["title"]: item for item in plan["work"]}

    def moved(old: str, new: str) -> timedelta:
        return _local(new).date() - _local(old).date()

    with_one, with_two = (moved(unit["old_opens_at"], unit["opens_at"]) for unit in (one, two))
    assert with_one < with_two
    assert moved(work["In two"]["old_due_at"], work["In two"]["due_at"]) == with_two
    assert moved(work["Sit it"]["old_due_at"], work["Sit it"]["due_at"]) == with_one
    # Outside any unit: with the last to open before it.
    assert moved(work["Read"]["old_due_at"], work["Read"]["due_at"]) == with_one


async def test_the_copy_is_the_same_class_for_new_students(api, term):
    plan = await _preview(api, term, start=START.isoformat())
    new = await _made(
        api, f"{term['path']}/copy", term["teacher"], name="Autumn", archive_old=True, **_as_is(plan)
    )
    assert (new["name"], new["member_count"], new["archived"], new["unit_count"]) == ("Autumn", 0, False, 3)
    rooms = {room["id"]: room for room in (await api.get("/classrooms", headers=term["teacher"])).json()["classrooms"]}
    old = rooms[term["id"]]
    assert old["archived"] and old["join_code"] != new["join_code"]
    assert new["deck_ids"] == old["deck_ids"] == [term["own"]]

    async def contents(room_id: str) -> list:
        units = (await api.get(f"/classrooms/{room_id}/curriculum", headers=term["teacher"])).json()["units"]
        return [
            (unit["title"], [(i["kind"], i["title"], i["deck_id"], i["lesson_keys"], i["text"], i["url"]) for i in unit["items"]])
            for unit in units
        ]

    assert await contents(new["id"]) == await contents(term["id"])

    tests = (await api.get("/tests", headers=term["teacher"])).json()
    mine = {test["title"]: test for test in tests if test["classroom_ids"] == [new["id"]]}
    assert set(mine) == {"In two", "Loose"}
    assert mine["In two"]["max_attempts"] == 2
    [question] = (await api.get(f"/tests/{mine['In two']['id']}", headers=term["teacher"])).json()["questions"]
    assert (question["prompt"], question["points"]) == ("山", 2)
    assert [(o["text"], o["is_correct"], o["note"]) for o in question["options"]] == [("hora", True, ""), ("řeka", False, "川")]
    homework = (await api.get("/assignments", params={"classroom_id": new["id"]}, headers=term["teacher"])).json()["assignments"]
    by_title = {item["title"]: item for item in homework}
    assert (by_title["Read"]["instructions"], by_title["Read"]["lesson_keys"]) == ("Twice", ["1"])
    # A paper of its own, also where it is set only through homework.
    assert by_title["Sit it"]["test_id"] not in (None, term["template"])


async def test_changing_or_deleting_one_leaves_the_other(api, term):
    plan = await _preview(api, term, start=START.isoformat())
    new = await _made(api, f"{term['path']}/copy", term["teacher"], name="Autumn", **_as_is(plan))
    before = (await api.get(f"{term['path']}/curriculum", headers=term["teacher"])).json()
    results = await api.get(f"/tests/{term['inside']}", headers=term["teacher"])
    for unit in (await api.get(f"/classrooms/{new['id']}/curriculum", headers=term["teacher"])).json()["units"]:
        gone = await api.delete(
            f"/classrooms/{new['id']}/units/{unit['id']}", params={"work": "delete"}, headers=term["teacher"]
        )
        assert gone.status_code == 200, gone.text
    assert (await api.delete(f"/classrooms/{new['id']}", headers=term["teacher"])).status_code == 204
    assert (await api.get(f"{term['path']}/curriculum", headers=term["teacher"])).json() == before
    assert (await api.get(f"/tests/{term['inside']}", headers=term["teacher"])).json() == results.json()


async def test_neither_students_nor_their_results_come_along(api, term):
    student = term["student"]
    started = await api.post(f"/tests/{term['loose']}/attempts", headers=student)
    assert started.status_code == 201, started.text
    session = started.json()
    [question] = session["questions"]
    handed_in = await api.post(
        f"/quiz/sessions/{session['id']}/submit",
        json={"answers": [{"question_id": question["id"], "option_id": question["options"][0]["id"]}]},
        headers=student,
    )
    assert handed_in.status_code == 200, handed_in.text

    plan = await _preview(api, term, start=START.isoformat())
    new = await _made(api, f"{term['path']}/copy", term["teacher"], name="Autumn", **_as_is(plan))
    assert (await api.get(f"/classrooms/{new['id']}", headers=student)).status_code == 404
    tests = (await api.get("/tests", headers=term["teacher"])).json()
    loose = {test["classroom_ids"][0]: test for test in tests if test["title"] == "Loose"}
    assert [(loose[room]["sat_count"], len(loose[room]["results"])) for room in (term["id"], new["id"])] == [(1, 1), (0, 0)]


async def test_without_dates_nothing_is_open_until_it_is_scheduled(api, term):
    plan = await _preview(api, term, mode="undated")
    assert {unit["opening"] for unit in plan["units"]} == {"later"}
    assert not any(item["due_at"] or item["available_from"] for item in plan["work"])
    new = await _made(
        api, f"{term['path']}/copy", term["teacher"], name="Someday", loose_unit_title="To place", **_as_is(plan)
    )
    units = (await api.get(f"/classrooms/{new['id']}/curriculum", headers=term["teacher"])).json()["units"]
    assert [unit["title"] for unit in units] == ["Always", "One", "Two", "To place"]
    assert sorted(item["title"] for item in units[-1]["items"]) == ["Loose", "Read"]

    joined = await api.post("/classrooms/join", json={"join_code": new["join_code"]}, headers=term["student"])
    assert joined.status_code == 200
    params = {"classroom_id": new["id"]}
    assert (await api.get("/assignments", params=params, headers=term["student"])).json()["assignments"] == []


async def test_a_copy_that_cannot_be_leaves_nothing_behind(api, term):
    plan = _as_is(await _preview(api, term, start=START.isoformat()))
    path = f"{term['path']}/copy"
    undated = {**plan, "work": [{**item, "due_at": None} for item in plan["work"]]}
    backwards = {
        **plan,
        "work": [{**item, "due_at": _day(0)} if item["available_from"] else item for item in plan["work"]],
    }
    stale = {**plan, "units": plan["units"][1:]}
    for body, reason in ((undated, "no deadline"), (backwards, "after the test opens"), (stale, "has changed")):
        refused = await api.post(path, json={"name": "Never", "archive_old": True, **body}, headers=term["teacher"])
        assert refused.status_code == 400 and reason in refused.text, refused.text
    [room] = (await api.get("/classrooms", headers=term["teacher"])).json()["classrooms"]
    assert (room["id"], room["archived"]) == (term["id"], False)
    assert len((await api.get("/tests", headers=term["teacher"])).json()) == 3


async def test_only_its_teacher_copies_a_class(api, term, register):
    stranger = await register("teacher")
    plan = _as_is(await _preview(api, term, start=START.isoformat()))
    for auth, code in ((term["student"], 403), (stranger, 404)):
        previewed = await api.post(f"{term['path']}/copy/preview", json={"start": "2030-01-01"}, headers=auth)
        copied = await api.post(f"{term['path']}/copy", json={"name": "Mine", **plan}, headers=auth)
        assert (previewed.status_code, copied.status_code) == (code, code)


async def test_what_the_preview_needs(api, term):
    path = f"{term['path']}/copy/preview"
    for body, code in (
        ({"mode": "weekdays"}, 422),
        ({"mode": "fit", "start": "2030-01-01"}, 422),
        ({"mode": "fit", "start": "2030-01-01", "end": "2030-01-02"}, 400),
        ({"start": "2030-01-01", "time_zone": "Mars/Base"}, 400),
    ):
        response = await api.post(path, json=body, headers=term["teacher"])
        assert response.status_code == code, (body, response.text)
