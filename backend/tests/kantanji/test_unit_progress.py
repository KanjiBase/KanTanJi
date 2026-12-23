"""When a unit is done, for its students and as their teacher sees it.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

from tests.kantanji.conftest import exercise

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

LESSONS = {"1": [("山", "やま", "hora"), ("空気", "くうき", "vzduch")], "2": [("川", "かわ", "řeka")]}


async def _answer(api, auth: dict, deck_id: str, readings: dict[str, str], assignment: str | None = None) -> None:
    """``readings``: what is typed for each word, by its row's id."""
    now = datetime.now(timezone.utc).isoformat()
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "deck_id": deck_id, "mode": "tango_to_reading",
        "assignment_id": assignment, "started_at": now, "completed_at": now, "meaning_language": "cs",
        "answers": [{"vocab_id": word, "text": text} for word, text in readings.items()],
    }
    response = await api.post("/sync", json={"operations": [operation]}, headers=auth)
    assert [result["status"] for result in response.json()["results"]] == ["applied"], response.text


async def _units(api, room: dict, who: str) -> list[dict]:
    response = await api.get(f"/classrooms/{room['id']}/curriculum", headers=room[who])
    assert response.status_code == 200, response.text
    return response.json()["units"]


async def _states(api, room: dict) -> list[tuple]:
    return [(item["done"], item["total"]) for unit in await _units(api, room, "student") for item in unit["items"]]


async def _finished(api, room: dict) -> list[int | None]:
    return [unit["finished_count"] for unit in await _units(api, room, "teacher")]


def _lessons(deck_id: str, keys: list[str] | None = None) -> dict:
    return exercise(deck_id, lesson_keys=keys)


async def test_lessons_are_done_word_by_word(api, classroom, course, plan):
    made, student = await course(LESSONS), classroom["student"]
    words = made["words"]
    await plan(
        classroom,
        {"title": "One", "items": [_lessons(made["slug"], ["1"])]},
        {"title": "All", "items": [_lessons(made["slug"])]},
    )
    assert await _states(api, classroom) == [(0, 2), (0, 3)]
    # Wrong, and one character off, are not right.
    await _answer(api, student, made["slug"], {words["山"]: "かわ", words["空気"]: "くうさ"})
    assert await _states(api, classroom) == [(0, 2), (0, 3)]

    await _answer(api, student, made["slug"], {words["山"]: "やま"})
    # Right once is enough, whatever comes after.
    await _answer(api, student, made["slug"], {words["山"]: "かわ"})
    assert await _states(api, classroom) == [(1, 2), (1, 3)]
    assert await _finished(api, classroom) == [0, 0]
    await _answer(api, student, made["slug"], {words["空気"]: "くうき"})
    assert await _states(api, classroom) == [(2, 2), (2, 3)]
    assert await _finished(api, classroom) == [1, 0]


async def test_words_without_kanji_belong_to_their_lesson(api, classroom, own_deck, plan):
    teacher, deck_id = classroom["teacher"], await own_deck(classroom["teacher"])
    deck = (await api.get(f"/decks/{deck_id}", headers=teacher)).json()
    [first, _] = [lesson["key"] for lesson in deck["lessons"]]
    rows = {item["surface"]: item["id"] for entry in deck["entries"] for item in entry["vocab"]}
    await plan(classroom, {"title": "One", "items": [_lessons(deck_id, [first])]})
    await _answer(api, classroom["student"], deck_id, {rows["山"]: "やま", rows["川"]: "かわ"})
    assert await _states(api, classroom) == [(1, 2)]


async def test_homework_is_done_when_passed_and_a_test_when_handed_in(api, classroom, course, plan):
    teacher, student = classroom["teacher"], classroom["student"]
    made, room = await course(LESSONS), [classroom["id"]]
    [unit] = (await plan(classroom, {"title": "One"}))["units"]
    homework = await api.post(
        "/assignments",
        json={"classroom_ids": room, "title": "Read", "kind": "deck_practice", "deck_id": made["slug"], "mode": "tango_to_reading",
              "question_count": 3, "min_pass_rate": 1.0, "unit_id": unit["id"]},
        headers=teacher,
    )
    test = await api.post(
        "/tests",
        json={"title": "Paper", "classroom_ids": room, "unit_id": unit["id"], "results_shown": "after_submit", "questions": [
            {"answer_type": "choice", "prompt": "山", "options": [{"text": "hora", "is_correct": True}, {"text": "řeka"}]}]},
        headers=teacher,
    )
    assert (homework.status_code, test.status_code) == (201, 201), (homework.text, test.text)
    assert await _states(api, classroom) == [(0, 1), (0, 1)]

    words = made["words"]
    wrong = {words["山"]: "x", words["空気"]: "x", words["川"]: "x"}
    await _answer(api, student, made["slug"], wrong, homework.json()["id"])
    assert await _states(api, classroom) == [(0, 1), (0, 1)]
    right = {words["山"]: "やま", words["空気"]: "くうき", words["川"]: "かわ"}
    await _answer(api, student, made["slug"], right, homework.json()["id"])
    # Failing it again afterwards takes nothing back.
    await _answer(api, student, made["slug"], wrong, homework.json()["id"])
    assert await _states(api, classroom) == [(1, 1), (0, 1)]
    assert await _finished(api, classroom) == [0]

    sitting = (await api.post(f"/tests/{test.json()['id']}/attempts", headers=student)).json()
    [question] = sitting["questions"]
    handed_in = await api.post(
        f"/quiz/sessions/{sitting['id']}/submit",
        json={"answers": [{"question_id": question["id"], "option_id": question["options"][1]["id"]}]},
        headers=student,
    )
    assert handed_in.status_code == 200, handed_in.text
    assert await _states(api, classroom) == [(1, 1), (1, 1)]
    assert await _finished(api, classroom) == [1]


async def test_only_students_of_the_class_are_counted(api, classroom, course, plan, register):
    made, teacher = await course({"1": LESSONS["1"][:1]}), classroom["teacher"]
    await plan(classroom, {"title": "One", "items": [_lessons(made["slug"])]})
    right = {made["words"]["山"]: "やま"}
    second, stranger = await register("student"), await register("student")
    for learner in (classroom["student"], second, stranger, teacher):
        await _answer(api, learner, made["slug"], right)
    room = (await api.get(f"/classrooms/{classroom['id']}", headers=teacher)).json()
    joined = await api.post("/classrooms/join", json={"join_code": room["join_code"]}, headers=second)
    assert joined.status_code == 200, joined.text
    # What they knew before joining counts.
    assert await _finished(api, classroom) == [2]


async def test_where_nothing_can_be_done_nothing_is_said(api, classroom, course, plan):
    made = await course(LESSONS)
    await plan(
        classroom,
        {"title": "Note", "items": [{"kind": "note", "title": "Book"}]},
        {"title": "Empty"},
        {"title": "Locked", "opening": "later", "items": [_lessons(made["slug"])]},
    )
    assert await _states(api, classroom) == [(None, None)]
    assert await _finished(api, classroom) == [None, None, None]
    # Each side is told only its own.
    assert {unit["finished_count"] for unit in await _units(api, classroom, "student")} == {None}
    assert {item["total"] for unit in await _units(api, classroom, "teacher") for item in unit["items"]} == {None}
