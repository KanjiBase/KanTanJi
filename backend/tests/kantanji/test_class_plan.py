"""A class that follows the order a course teaches its kanji in."""

from __future__ import annotations

from datetime import datetime

import pytest

from tests.kantanji.conftest import exercise

#: 山 川 | 空 花 | 気, with words that need kanji taught later.
LESSONS = {
    "1": [("山", "やま", "hora"), ("川", "かわ", "řeka")],
    "2": [("空気", "くうき", "vzduch"), ("花", "はな", "květina")],
    "3": [("気", "き", "duch")],
}


def _plan(deck: dict, **chosen) -> dict:
    return {"deck_id": deck["slug"], **chosen}


async def _units(api, room: str, auth: dict) -> list[dict]:
    return (await api.get(f"/classrooms/{room}/curriculum", headers=auth)).json()["units"]


async def test_a_class_made_from_a_range_has_every_kanji_once(api, register, course):
    teacher, deck = await register("teacher"), await course(LESSONS)
    plan = _plan(
        deck, first_character="川", pace="characters", size=3, exercises=["tango_to_imi", "tango_to_reading"],
        readable=True, opening="at", first_at="2027-03-26T11:00:00Z", weekdays=[0, 4], time_zone="Europe/Prague",
    )
    preview = await api.post("/class-plans/preview", json=plan, headers=teacher)
    assert preview.status_code == 200, preview.text
    assert [(unit["title"], unit["characters"]) for unit in preview.json()["units"]] == [
        ("川 – 花", ["川", "空", "花"]), ("気", ["気"])
    ]

    made = await api.post(
        "/classrooms",
        json={"name": "New", "ordering": {"deck_id": deck["slug"], "first_character": "川"}, "plan": plan},
        headers=teacher,
    )
    assert made.status_code == 201, made.text
    room = made.json()
    assert (room["unit_count"], room["ordering"]["deck_id"], room["first_character"], room["last_character"]) == (
        2, deck["slug"], "川", None
    )
    first, second = await _units(api, room["id"], teacher)
    assert [first["characters"], second["characters"]] == [["川", "空", "花"], ["気"]]
    assert [datetime.fromisoformat(unit["opens_at"]) for unit in (first, second)] == [
        datetime.fromisoformat(unit["opens_at"]) for unit in preview.json()["units"]
    ]
    assert [step["settings"] for step in first["items"]] == [
        {"characters": ["川", "空", "花"], "readable_to": "花", "mode": mode}
        for mode in ("tango_to_imi", "tango_to_reading")
    ]
    curriculum = (await api.get(f"/classrooms/{room['id']}/curriculum", headers=teacher)).json()
    assert curriculum["unplanned"] == []


async def test_whole_lessons_stay_lessons_and_a_cut_one_becomes_characters(api, register, course):
    teacher, deck = await register("teacher"), await course(LESSONS)
    room = (
        await api.post(
            "/classrooms", json={"name": "New", "plan": _plan(deck, first_character="花")}, headers=teacher
        )
    ).json()
    first, second = await _units(api, room["id"], teacher)
    assert (first["title"], first["characters"]) == ("Lesson 2", ["花"])
    assert [unit["items"][0]["settings"] for unit in (first, second)] == [
        {"characters": ["花"]}, {"lesson_keys": ["3"]}
    ]


async def test_an_exercise_without_words_is_left_out(api, register, course):
    teacher, deck = await register("teacher"), await course(LESSONS)
    plan = _plan(deck, lesson_keys=["2"], pace="characters", readable=True)
    room = (await api.post("/classrooms", json={"name": "New", "plan": plan}, headers=teacher)).json()
    air, flower = await _units(api, room["id"], teacher)
    # 空気 needs 気, which is taught later.
    assert (air["characters"], air["items"]) == (["空"], [])
    assert (flower["characters"], len(flower["items"])) == (["花"], 1)


async def test_what_is_not_planned_yet_is_told_to_the_teacher_alone(api, classroom, course, plan):
    deck = await course(LESSONS)
    path = f"/classrooms/{classroom['id']}"
    changed = await api.patch(
        path, json={"ordering": {"deck_id": deck["slug"], "last_character": "花"}}, headers=classroom["teacher"]
    )
    assert changed.status_code == 200, changed.text
    curriculum = await plan(
        classroom,
        {"title": "Lesson", "items": [exercise(deck["slug"], lesson_keys=["1"])]},
        {"title": "Named", "characters": ["空"]},
    )
    assert curriculum["unplanned"] == ["花"]
    seen = (await api.get(f"{path}/curriculum", headers=classroom["student"])).json()
    assert (seen["unplanned"], seen["units"][1]["characters"]) == ([], ["空"])

    # The next units take it from there.
    more = await api.post(
        f"{path}/units/build",
        json=_plan(deck, first_character="花", last_character="花", pace="characters", size=10, limit=1),
        headers=classroom["teacher"],
    )
    assert more.status_code == 201, more.text
    assert (more.json()["unplanned"], more.json()["units"][-1]["characters"]) == ([], ["花"])

    none = await api.patch(path, json={"ordering": {}}, headers=classroom["teacher"])
    assert (none.json()["ordering"], none.json()["last_character"]) == (None, None)


async def test_the_characters_of_a_closed_unit_stay_unsaid(api, classroom, plan):
    await plan(classroom, {"title": "Later", "opening": "later", "characters": ["山"]})
    [unit] = await _units(api, classroom["id"], classroom["student"])
    assert unit["characters"] is None


@pytest.mark.parametrize(
    "wrong",
    [
        {"first_character": "犬"},
        {"first_character": "花", "last_character": "山"},
        {"lesson_keys": ["9"]},
        {"exercises": ["no_such"]},
        {"opening": "at", "first_at": "2027-03-26T11:00:00Z", "time_zone": "Mars/Base"},
        {"deck_id": "no-such-deck"},
    ],
    ids=str,
)
async def test_a_plan_that_cannot_be_made_makes_no_class(api, register, course, wrong):
    teacher, deck = await register("teacher"), await course(LESSONS)
    plan = {**_plan(deck), **wrong}
    for path, body in (("/class-plans/preview", plan), ("/classrooms", {"name": "New", "plan": plan})):
        refused = await api.post(path, json=body, headers=teacher)
        assert refused.status_code == 400, (path, refused.text)
    assert (await api.get("/classrooms", headers=teacher)).json()["classrooms"] == []


async def test_only_a_teacher_plans(api, register, course):
    student, deck = await register("student"), await course(LESSONS)
    assert (await api.post("/class-plans/preview", json=_plan(deck), headers=student)).status_code == 403


async def test_a_deck_of_somebody_else_is_no_ordering(api, classroom, register, own_deck):
    theirs = await own_deck(await register("teacher"))
    refused = await api.patch(
        f"/classrooms/{classroom['id']}", json={"ordering": {"deck_id": theirs}}, headers=classroom["teacher"]
    )
    assert refused.status_code == 400


async def test_only_what_is_not_planned_yet_can_be_asked_for(api, register, course):
    teacher, deck = await register("teacher"), await course(LESSONS)
    for chosen, planned in (
        ({"pace": "characters", "size": 2}, ["山", "花"]),
        # Half a lesson is its kanji, not the lesson.
        ({"pace": "lessons"}, ["山"]),
    ):
        plan = _plan(deck, characters=["山", "花", "気"], limit=1, **chosen)
        preview = await api.post("/class-plans/preview", json=plan, headers=teacher)
        assert [unit["characters"] for unit in preview.json()["units"]] == [planned], preview.text


async def test_a_plan_can_come_with_homework_and_tests(api, register, course):
    teacher, student, deck = await register("teacher"), await register("student"), await course(LESSONS)
    plan = _plan(
        deck, exercises=["tango_to_reading", None], homework="Homework", test="Test", test_every=2,
        opening="at", first_at="2099-03-02T08:00:00Z",
    )
    room = (await api.post("/classrooms", json={"name": "New", "plan": plan}, headers=teacher)).json()
    units = await _units(api, room["id"], teacher)
    assert [[step["kind"] for step in unit["items"]] for unit in units] == [
        ["exercise", "exercise", "homework"], ["exercise", "exercise", "homework", "test"], ["exercise", "exercise", "homework"],
    ]
    assert units[0]["items"][2]["title"] == f"Homework: {units[0]['title']}"
    # Due when the next unit opens; the last one after as long.
    assert [unit["items"][2]["due_at"] for unit in units] == [units[1]["opens_at"], units[2]["opens_at"], "2099-03-23T08:00:00Z"]
    homework = (await api.get(f"/assignments/{units[1]['items'][2]['assignment_id']}", headers=teacher)).json()
    assert [(part["settings"]["mode"], part["settings"]["lesson_keys"]) for part in homework["parts"]] == [
        ("tango_to_reading", ["2"]), ("tango_to_imi", ["2"]),
    ]
    test = (await api.get(f"/tests/{units[1]['items'][3]['test_id']}", headers=teacher)).json()
    assert {question["prompt"] for question in test["questions"]} == {"山", "川", "空気", "花"}
    # It opens with its unit.
    await api.post("/classrooms/join", json={"join_code": room["join_code"]}, headers=student)
    assert (await api.get("/tests/available", headers=student)).json() == []
