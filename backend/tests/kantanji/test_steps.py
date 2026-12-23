"""Steps of a unit: what an exercise asks, and when it is done."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from tests.kantanji.conftest import exercise

LESSONS = {
    "1": [("山", "やま", "hora"), ("川", "かわ", "řeka")],
    "2": [("空気", "くうき", "vzduch"), ("花", "はな", "květina")],
}


async def _practise(api, auth: dict, deck: dict, answers: dict[str, str], mode="tango_to_reading", **chosen):
    now = datetime.now(timezone.utc).isoformat()
    field = "text" if mode == "tango_to_reading" else "chosen_meaning"
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "deck_id": deck["slug"], "mode": mode,
        "started_at": now, "completed_at": now, "meaning_language": "cs", **chosen,
        "answers": [{"vocab_id": deck["words"][word], field: text} for word, text in answers.items()],
    }
    [result] = (await api.post("/sync", json={"operations": [operation]}, headers=auth)).json()["results"]
    return result


async def _steps(api, room: dict, who: str = "student") -> list[dict]:
    response = await api.get(f"/classrooms/{room['id']}/curriculum", headers=room[who])
    return [step for unit in response.json()["units"] for step in unit["items"]]


async def test_an_exercise_that_names_one_counts_only_that_one(api, classroom, course, plan):
    deck, student = await course(LESSONS), classroom["student"]
    await plan(
        classroom,
        {"items": [exercise(deck["slug"], characters=["山", "川"], mode=mode)
                   for mode in ("tango_to_imi", "tango_to_reading", None)]},
    )
    done = await _practise(api, student, deck, {"山": "やま"}, characters=["山", "川"])
    assert done["status"] == "applied", done
    meaning, reading, either = await _steps(api, classroom)
    assert [(step["done"], step["total"]) for step in (meaning, reading, either)] == [(0, 2), (1, 2), (1, 2)]
    # What is left to ask is told to the student alone.
    assert (len(meaning["left"]), reading["left"]) == (2, [deck["words"]["川"]])
    assert {step["left"] for step in await _steps(api, classroom, "teacher")} == {None}


async def test_a_session_on_chosen_characters_is_graded_against_them(api, classroom, course):
    deck, student = await course(LESSONS), classroom["student"]
    outside = await _practise(api, student, deck, {"花": "はな"}, characters=["山"])
    assert outside["status"] == "rejected"
    too_hard = await _practise(api, student, deck, {"空気": "くうき"}, characters=["空"], readable_to="花")
    assert too_hard["status"] == "rejected"
    picked = await _practise(api, student, deck, {"花": "はな"}, word_ids=[deck["words"]["花"]])
    assert picked["status"] == "applied", picked


async def test_a_class_studies_the_characters_of_its_exercises(api, classroom, course, plan):
    deck = await course(LESSONS)
    await plan(
        classroom,
        {"items": [exercise(deck["slug"], characters=["山"])]},
        {"items": [exercise(deck["slug"], characters=["花", "山"]), exercise(deck["slug"], lesson_keys=["1"])]},
    )
    [room] = (await api.get("/classrooms", headers=classroom["student"])).json()["classrooms"]
    [study] = room["studies"]
    assert (study["lesson_keys"], study["characters"]) == (["1"], ["山", "花"])

    # And My progress counts those.
    await _practise(api, classroom["student"], deck, {"花": "はな", "空気": "くうき"})
    report = await api.get(
        "/stats/me", params={"classroom_id": classroom["id"]}, headers=classroom["student"]
    )
    assert report.status_code == 200, report.text
    assert "花" in report.text and "空" not in {stat["kanji"] for stat in report.json()["kanji"]}


@pytest.mark.parametrize(
    "step",
    [
        {"kind": "no_such"},
        {"kind": "note"},
        {"kind": "note", "title": "t", "settings": {"surprise": 1}},
        {"kind": "note", "settings": {"url": "javascript:alert(1)"}},
        {"mode": "no_such"},
        {"characters": ["犬"]},
        {"word_ids": ["nonsense"]},
        {"question_count": 0},
        {"surprise": 1},
    ],
    ids=str,
)
async def test_a_step_that_makes_no_sense_is_refused(api, classroom, course, step):
    given = step if "kind" in step else exercise((await course(LESSONS))["slug"], **step)
    refused = await api.post(
        f"/classrooms/{classroom['id']}/units",
        json={"title": "Unit", "items": [given]},
        headers=classroom["teacher"],
    )
    assert refused.status_code == 400, refused.text


async def test_switches_of_another_exercise_are_dropped(api, classroom, course, plan):
    deck = await course(LESSONS)
    options = {"require_kanji": True, "no_such": True}
    await plan(
        classroom,
        {"items": [exercise(deck["slug"], mode=mode, options=options)
                   for mode in ("imi_to_reading", "tango_to_reading")]},
    )
    writing, reading = await _steps(api, classroom, "teacher")
    assert writing["settings"]["options"] == {"require_kanji": True}
    assert "options" not in reading["settings"]
