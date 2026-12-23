"""Homework and tests made of parts.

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

LESSONS = {"1": [("山", "やま", "hora"), ("川", "かわ", "řeka")], "2": [("空", "そら", "obloha"), ("海", "うみ", "moře")]}
TYPED = {"answer_type": "text", "prompt": "学生", "expected_text": "がくせい"}
CHOICE = {"prompt": "山", "options": [{"text": "hora", "is_correct": True}, {"text": "řeka", "note": "川"}]}


def asks(*questions: dict, **more) -> dict:
    return {"kind": "questions", "questions": list(questions), **more}


async def _set(api, room: dict, *parts: dict, **fields) -> dict:
    body = {"title": "Homework", "classroom_ids": [room["id"]], "parts": list(parts), **fields}
    response = await api.post("/assignments", json=body, headers=room["teacher"])
    assert response.status_code == 201, response.text
    return response.json()


async def _made(api, room: dict, *parts: dict, **fields) -> dict:
    body = {"title": "Test", "classroom_ids": [room["id"]], "results_shown": "after_submit", "parts": list(parts), **fields}
    response = await api.post("/tests", json=body, headers=room["teacher"])
    assert response.status_code == 201, response.text
    return response.json()


async def _seen(api, room: dict, homework: dict, who: str = "student") -> dict:
    response = await api.get(f"/assignments/{homework['id']}", headers=room[who])
    assert response.status_code == 200, response.text
    return response.json()


async def _start(api, room: dict, homework: dict, part: dict):
    return await api.post(
        f"/assignments/{homework['id']}/attempts", params={"part_id": part["id"]}, headers=room["student"]
    )


async def _sit(api, room: dict, homework: dict, part: dict, answer: str) -> dict:
    """A paper with one typed question, handed in."""
    paper = await _start(api, room, homework, part)
    assert paper.status_code == 201, paper.text
    paper = paper.json()
    answers = [{"question_id": question["id"], "text": answer} for question in paper["questions"]]
    done = await api.post(f"/quiz/sessions/{paper['id']}/submit", json={"answers": answers}, headers=room["student"])
    assert done.status_code == 200, done.text
    return done.json()


async def _practise(api, room: dict, course: dict, homework: dict, part: str | None, right: bool = True, **more) -> dict:
    """The exercise on lesson 1, done on the device."""
    words = {"山": "やま", "川": "かわ"}
    now = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "deck_id": course["slug"], "mode": "tango_to_reading",
        "assignment_id": homework["id"], "step_id": part, "completed_at": now, "lesson_keys": ["1"],
        "meaning_language": "cs", **more,
        "answers": [
            {"vocab_id": course["words"][word], "text": reading if right else "まちがい"} for word, reading in words.items()
        ],
    }
    response = await api.post("/sync", json={"operations": [operation]}, headers=room["student"])
    return response.json()["results"][0]


async def _mark(api, room: dict, part: dict) -> str:
    operation = {"op_id": str(uuid.uuid4()), "kind": "step.marked", "step_id": part["id"], "done": True}
    response = await api.post("/sync", json={"operations": [operation]}, headers=room["student"])
    return response.json()["results"][0]["status"]


def reading_of(course: dict, **settings) -> dict:
    return exercise(course["slug"], mode="tango_to_reading", lesson_keys=["1"], **settings)


async def test_homework_is_passed_once_each_part_is(api, classroom, course, plan):
    deck = await course(LESSONS)
    homework = await _set(
        api, classroom, reading_of(deck), asks(TYPED), {"kind": "reading", "settings": {"text": "山", "mark": True}},
        {"kind": "note", "title": "Only to know"}, min_pass_rate=0.8,
    )
    assert homework["kind"] == "set" and [part["kind"] for part in homework["parts"]] == ["exercise", "questions", "reading", "note"]
    await plan(
        classroom,
        {"items": [{"kind": "homework", "assignment_id": homework["id"]}, {"kind": "note", "title": "After"}]},
    )
    practice, questions, text, note = homework["parts"]

    first = await _practise(api, classroom, deck, homework, practice["id"])
    assert first["status"] == "applied" and first["submission"]["passed"] is False, first
    wrong = await _sit(api, classroom, homework, questions, "せんせい")
    assert wrong["submission"]["handed_in"] is False
    assert (await _sit(api, classroom, homework, questions, "がくせい"))["submission"]["passed"] is False
    seen = await _seen(api, classroom, homework)
    assert [(part["done"], part["total"]) for part in seen["parts"]] == [(1, 1), (1, 1), (0, 1), (None, None)]
    assert seen["parts"][1]["result"]["attempts"] == 2
    curriculum = (await api.get(f"/classrooms/{classroom['id']}/curriculum", headers=classroom["student"])).json()
    assert curriculum["units"][0]["items"][0]["done"] == 0

    assert await _mark(api, classroom, note) == "rejected"
    assert await _mark(api, classroom, text) == "applied"
    seen = await _seen(api, classroom, homework)
    assert seen["my_submission"]["passed"] and seen["my_submission"]["attempts"] == 3
    [student] = (await _seen(api, classroom, homework, "teacher"))["submissions"]
    assert student["passed"] and len(student["parts"]) == 3
    curriculum = (await api.get(f"/classrooms/{classroom['id']}/curriculum", headers=classroom["student"])).json()
    assert curriculum["units"][0]["items"][0]["done"] == 1


async def test_or_once_the_average_is_enough(api, classroom):
    homework = await _set(api, classroom, asks(TYPED), asks(TYPED), pass_rule="total", min_pass_rate=0.5)
    one, two = homework["parts"]
    assert (await _sit(api, classroom, homework, one, "せんせい"))["submission"]["passed"] is False
    done = (await _sit(api, classroom, homework, two, "がくせい"))["submission"]
    assert (done["passed"], done["best_pass_rate"], done["best_score"], done["max_score"]) == (True, 0.5, 1, 2)


async def test_parts_one_after_another_open_in_turn(api, classroom, course):
    deck = await course(LESSONS)
    secret = {"kind": "reading", "title": "Tale", "settings": {"text": "秘密", "mark": True}}
    homework = await _set(api, classroom, asks(TYPED), reading_of(deck), secret, in_order=True)
    first, second, third = homework["parts"]
    seen = await _seen(api, classroom, homework)
    assert [part["is_open"] for part in seen["parts"]] == [True, False, False]
    assert seen["parts"][1]["deck_id"] is None and "秘密" not in str(seen) and seen["parts"][2]["title"] == "Tale"

    refused = await _start(api, classroom, homework, second)
    assert refused.status_code == 400 and "before this one" in refused.json()["detail"]
    assert (await _practise(api, classroom, deck, homework, second["id"]))["status"] == "rejected"
    assert await _mark(api, classroom, third) == "rejected"

    await _sit(api, classroom, homework, first, "せんせい")
    assert (await _start(api, classroom, homework, second)).status_code == 400
    await _sit(api, classroom, homework, first, "がくせい")
    assert (await _start(api, classroom, homework, second)).status_code == 201
    assert (await _practise(api, classroom, deck, homework, second["id"]))["status"] == "applied"
    assert await _mark(api, classroom, third) == "applied"
    assert (await _seen(api, classroom, homework))["my_submission"]["passed"]


async def test_an_app_from_before_there_were_parts(api, classroom, course):
    """It names no part, and may do and change homework that is one exercise."""
    deck = await course(LESSONS)
    homework = await _set(api, classroom, reading_of(deck, question_count=2))
    assert (homework["kind"], homework["deck_id"], homework["mode"], homework["lesson_keys"], homework["question_count"]) == (
        "deck_practice", deck["slug"], "tango_to_reading", ["1"], 2,
    )
    assert (await _practise(api, classroom, deck, homework, None))["submission"]["passed"]
    path = f"/assignments/{homework['id']}"
    body = {"kind": "deck_practice", "deck_id": deck["slug"], "mode": "tango_to_imi"}
    changed = (await api.patch(path, json=body, headers=classroom["teacher"])).json()
    assert changed["mode"] == "tango_to_imi" and changed["passed_count"] == 1

    several = await _set(api, classroom, reading_of(deck), asks(TYPED))
    assert (await _practise(api, classroom, deck, several, None))["status"] == "rejected"
    refused = await api.patch(f"/assignments/{several['id']}", json=body, headers=classroom["teacher"])
    assert refused.status_code == 400 and "several parts" in refused.json()["detail"]


async def test_changing_parts_keeps_what_was_handed_in_for_those_that_stay(api, classroom):
    homework = await _set(api, classroom, asks(TYPED), asks(TYPED, title="Second"))
    one, two = homework["parts"]
    await _sit(api, classroom, homework, one, "がくせい")
    await _sit(api, classroom, homework, two, "せんせい")
    path = f"/assignments/{homework['id']}"
    # The first goes to the end, renamed, its questions left alone; the second goes away.
    kept = {"id": one["id"], "kind": "questions", "title": "Kept"}
    note = {"kind": "note", "title": "Note"}
    changed = await api.patch(path, json={"parts": [note, kept]}, headers=classroom["teacher"])
    assert changed.status_code == 200, changed.text
    changed = changed.json()
    assert [part["title"] for part in changed["parts"]] == ["Note", "Kept"]
    assert changed["parts"][1]["questions"][0]["id"] == one["questions"][0]["id"]
    assert changed["passed_count"] == 1 and changed["submissions"][0]["attempts"] == 1
    gone = await api.patch(path, json={"parts": [{"id": two["id"], **asks(TYPED)}]}, headers=classroom["teacher"])
    assert gone.status_code == 400
    only_note = await api.patch(path, json={"parts": [note]}, headers=classroom["teacher"])
    assert only_note.status_code == 400 and "something to do" in only_note.json()["detail"]


@pytest.mark.parametrize("part", [{"kind": "homework"}, {"kind": "nothing"}, asks(), {"kind": "exercise"}, {"kind": "test"}])
async def test_a_part_has_to_make_sense(api, classroom, part):
    body = {"title": "x", "classroom_ids": [classroom["id"]], "parts": [part]}
    assert (await api.post("/assignments", json=body, headers=classroom["teacher"])).status_code in (400, 404)
    refused = await api.post("/tests", json={**body, "results_shown": "after_submit"}, headers=classroom["teacher"])
    assert refused.status_code == 400


async def test_questions_in_homework_keep_their_key_and_their_limits(api, classroom):
    drawn_from = {"deck_id": "x"}
    homework = await _set(
        api, classroom,
        asks(TYPED, settings={"max_attempts": 2, "results_shown": "after_last_attempt", "drawn_from": drawn_from}),
        {"kind": "note", "title": "Note"},
    )
    [part, _] = homework["parts"]
    assert part["questions"][0]["expected_text"] == "がくせい" and part["settings"]["drawn_from"] == drawn_from
    for seen in (await _seen(api, classroom, homework), (await api.get("/assignments", headers=classroom["student"])).json()):
        assert "がくせい" not in str(seen) and "drawn_from" not in str(seen) and "学生" not in str(seen)
    paper = (await _start(api, classroom, homework, part)).json()
    assert "がくせい" not in str(paper)
    first = await _sit(api, classroom, homework, part, "せんせい")
    assert first["review"] == [] and first["release"]["shown"] is False
    last = await _sit(api, classroom, homework, part, "がくせい")
    assert last["review"] and (await _start(api, classroom, homework, part)).status_code == 400
    mine = await api.get(
        f"/assignments/{homework['id']}/my-results", params={"part_id": part["id"]}, headers=classroom["student"]
    )
    assert [len(one["questions"]) for one in mine.json()["attempts"]] == [1, 1]

    # Shown on closing: it has to close.
    body = {"title": "x", "classroom_ids": [classroom["id"]], "parts": [asks(TYPED, settings={"results_shown": "on_close"})]}
    refused = await api.post("/assignments", json=body, headers=classroom["teacher"])
    assert refused.status_code == 400 and "deadline" in refused.json()["detail"]


async def test_a_test_goes_with_what_its_questions_are_about(api, classroom):
    text = {"kind": "reading", "title": "Tale", "settings": {"text": "昔々", "mark": True}}
    test = await _made(api, classroom, text, asks(CHOICE, title="On the tale"), {"kind": "note", "title": "Now kana"}, asks(TYPED))
    assert test["question_count"] == 2 and [one["position"] for one in test["questions"]] == [0, 1]
    [seen] = (await api.get("/tests/available", headers=classroom["student"])).json()
    assert seen["parts"] == [] and "昔々" not in str(seen)
    paper = (await api.post(f"/tests/{test['id']}/attempts", headers=classroom["student"])).json()
    assert [(one["title"], one["start"], [m["kind"] for m in one["materials"]]) for one in paper["sections"]] == [
        ("On the tale", 0, ["reading"]), ("", 1, ["note"]),
    ]
    assert paper["sections"][0]["materials"][0]["settings"] == {"text": "昔々"}

    # Questions alone are what an app from before there were parts can change.
    path = f"/tests/{test['id']}"
    refused = await api.patch(path, json={"questions": [TYPED]}, headers=classroom["teacher"])
    assert refused.status_code == 400 and "several parts" in refused.json()["detail"]
    parts = [{"id": test["parts"][3]["id"], "kind": "questions"}]
    left = await api.patch(path, json={"parts": parts}, headers=classroom["teacher"])
    assert [one["id"] for one in left.json()["questions"]] == [test["questions"][1]["id"]]
    changed = await api.patch(path, json={"questions": [CHOICE]}, headers=classroom["teacher"])
    assert changed.json()["questions"][0]["prompt"] == "山"


async def test_everybody_sits_the_questions_that_were_drawn(api, classroom, course):
    deck = await course(LESSONS)
    for mode, kind in (("tango_to_imi", "choice"), ("imi_to_tango", "choice"), ("tango_to_reading", "text"), ("imi_to_reading", "text")):
        chosen = {"mode": mode, "question_count": 3, "characters": ["山", "川", "空"]}
        drawn = await api.post(
            "/tests/draw", json={"deck_id": deck["slug"], "settings": chosen}, headers=classroom["teacher"]
        )
        assert drawn.status_code == 200, drawn.text
        questions = drawn.json()["questions"]
        assert len(questions) == 3 and {one["answer_type"] for one in questions} == {kind}
        meant = {"hora", "řeka", "obloha"} if mode.startswith("imi") else {"山", "川", "空"}
        assert {one["prompt"] for one in questions} == meant
        test = await _made(api, classroom, asks(*questions, settings={"drawn_from": {"deck_id": deck["slug"], **chosen}}))
        papers = [
            (await api.post(f"/tests/{test['id']}/attempts", headers=classroom["student"])).json() for _ in range(2)
        ]
        assert [q["id"] for q in papers[0]["questions"]] == [q["id"] for q in papers[1]["questions"]]
    assert (
        await api.post("/tests/draw", json={"deck_id": deck["slug"], "settings": chosen}, headers=classroom["student"])
    ).status_code == 403
    nothing = {"deck_id": deck["slug"], "settings": {"mode": "tango_to_imi", "characters": ["犬"]}}
    assert (await api.post("/tests/draw", json=nothing, headers=classroom["teacher"])).status_code == 400


async def test_a_file_in_homework_and_in_a_test(api, classroom, register, plan):
    async def upload(name: str) -> str:
        answer = await api.post(
            f"/classrooms/{classroom['id']}/files", files={"file": (name, b"%PDF-1.4 " + name.encode())},
            headers=classroom["teacher"],
        )
        return answer.json()["id"]

    async def opens(file: str, auth: dict) -> bool:
        return (await api.get(f"/files/{file}/link", headers=auth)).status_code == 200

    async def listed() -> list[str]:
        answer = await api.get(f"/classrooms/{classroom['id']}/files", headers=classroom["student"])
        return [one["name"] for one in answer.json()["files"]]

    student, sheet, later, exam = classroom["student"], await upload("sheet.pdf"), await upload("later.pdf"), await upload("exam.pdf")
    # The homework is also set for a class the file is not of.
    other = (await api.post("/classrooms", json={"name": "Other"}, headers=classroom["teacher"])).json()
    outsider = await register("student")
    await api.post("/classrooms/join", json={"join_code": other["join_code"]}, headers=outsider)
    homework = await _set(
        api, classroom, {"kind": "file", "file_id": sheet}, asks(TYPED), {"kind": "file", "file_id": later},
        in_order=True, classroom_ids=[classroom["id"], other["id"]],
    )
    opens_at = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    test = await _made(api, classroom, {"kind": "file", "file_id": exam}, asks(TYPED), available_from=opens_at)
    assert await listed() == ["sheet.pdf"]
    assert [await opens(file, student) for file in (sheet, later, exam)] == [True, False, False]
    assert await opens(sheet, outsider) and not await opens(sheet, await register("student"))
    await _sit(api, classroom, homework, homework["parts"][1], "がくせい")
    assert await opens(later, student) and await listed() == ["later.pdf", "sheet.pdf"]
    # What goes with a test is not listed before it is sat.
    await api.patch(f"/tests/{test['id']}", json={"clear_available_from": True}, headers=classroom["teacher"])
    assert await opens(exam, student) and await listed() == ["later.pdf", "sheet.pdf"]

    # In a unit that has not opened, nothing of it does.
    await plan(classroom, {"opening": "later", "items": [{"kind": "homework", "assignment_id": homework["id"]}]})
    assert not await opens(sheet, student) and await listed() == []

    strange = await register("teacher")
    room = (await api.post("/classrooms", json={"name": "Class"}, headers=strange)).json()
    body = {"title": "x", "classroom_ids": [room["id"]], "parts": [{"kind": "file", "file_id": sheet, "settings": {"mark": True}}]}
    assert (await api.post("/assignments", json=body, headers=strange)).status_code == 400


async def test_a_copied_class_has_the_parts_of_its_own(api, classroom, plan):
    file = (
        await api.post(
            f"/classrooms/{classroom['id']}/files", files={"file": ("a.pdf", b"%PDF-1.4 a")}, headers=classroom["teacher"]
        )
    ).json()["id"]
    sheet = {"kind": "file", "file_id": file}
    test = await _made(api, classroom, sheet, asks(TYPED), classroom_ids=[])
    homework = await _set(api, classroom, sheet, asks(CHOICE, title="Mine"), {"kind": "test", "test_id": test["id"]})
    await plan(classroom, {"items": [{"kind": "homework", "assignment_id": homework["id"]}]})
    path, auth = f"/classrooms/{classroom['id']}", classroom["teacher"]
    dates = (await api.post(f"{path}/copy/preview", json={"mode": "undated", "time_zone": "UTC"}, headers=auth)).json()
    body = {
        "name": "Copy", "units": [{"id": one["id"], "opening": "now"} for one in dates["units"]],
        "work": [{"id": one["id"]} for one in dates["work"]],
    }
    copied = await api.post(f"{path}/copy", json=body, headers=auth)
    assert copied.status_code == 201, copied.text
    [copy] = (await api.get("/assignments", params={"classroom_id": copied.json()["id"]}, headers=auth)).json()["assignments"]
    assert [part["kind"] for part in copy["parts"]] == ["file", "questions", "test"]
    assert copy["parts"][0]["file"]["id"] != file and copy["parts"][2]["test_id"] != test["id"]
    assert copy["parts"][1]["questions"][0]["options"][1]["note"] == "川"
    paper = (await api.get(f"/tests/{copy['parts'][2]['test_id']}", headers=auth)).json()
    assert paper["parts"][0]["file"]["id"] == copy["parts"][0]["file"]["id"]

    # A second one like it in the same class shows the same file and test.
    [step] = (await api.get(f"{path}/curriculum", headers=auth)).json()["units"][0]["items"]
    twice = (await api.post(f"{path}/steps/{step['id']}/copy", headers=auth)).json()["units"][0]["items"]
    second = (await api.get(f"/assignments/{twice[1]['assignment_id']}", headers=auth)).json()
    assert second["id"] != homework["id"] and second["parts"][2]["test_id"] == test["id"]


async def test_a_deleted_test_holds_nobody_back(api, classroom):
    test = await _made(api, classroom, asks(TYPED), classroom_ids=[])
    homework = await _set(api, classroom, asks(TYPED), {"kind": "test", "test_id": test["id"]})
    questions, sat = homework["parts"]
    await _sit(api, classroom, homework, questions, "がくせい")
    assert (await _seen(api, classroom, homework))["my_submission"]["passed"] is False
    assert (await api.delete(f"/tests/{test['id']}", headers=classroom["teacher"])).status_code == 204
    seen = await _seen(api, classroom, homework)
    assert seen["my_submission"]["passed"] and seen["parts"][1]["available"] is False
    refused = await _start(api, classroom, homework, sat)
    assert refused.status_code == 400 and "deleted" in refused.json()["detail"]


async def test_a_test_no_class_has_any_more_stays_in_homework(api, classroom):
    test = await _made(api, classroom, asks(TYPED))
    homework = await _set(api, classroom, asks(TYPED), {"kind": "test", "test_id": test["id"]})
    kept = await api.patch(f"/tests/{test['id']}", json={"classroom_ids": []}, headers=classroom["teacher"])
    assert kept.status_code == 200
    assert [part["kind"] for part in (await _seen(api, classroom, homework))["parts"]] == ["questions", "test"]


async def test_a_paper_is_only_for_the_one_who_sits_it(api, classroom, register):
    """Handed in by nobody, it would tell its answers without using up an attempt."""
    test = await _made(api, classroom, asks(CHOICE), max_attempts=2, results_shown="after_last_attempt")
    paper = (await api.post(f"/tests/{test['id']}/attempts", headers=classroom["student"])).json()
    path, [question] = f"/quiz/sessions/{paper['id']}", paper["questions"]
    answer = {"question_id": question["id"], "option_id": question["options"][0]["id"]}
    for auth in ({}, await register("student")):
        assert (await api.get(path, headers=auth)).status_code == 404
        assert (await api.post(f"{path}/submit", json={"answers": [answer]}, headers=auth)).status_code == 404
        assert (await api.post(f"{path}/answers", json=answer, headers=auth)).status_code == 404
    # Nor question by question.
    assert (await api.post(f"{path}/answers", json=answer, headers=classroom["student"])).status_code == 400
    done = await api.post(f"{path}/submit", json={"answers": [answer]}, headers=classroom["student"])
    assert done.status_code == 200 and done.json()["review"] == []


async def test_an_attempt_uses_the_switches_the_homework_has(api, classroom, course):
    deck = await course(LESSONS)
    homework = await _set(api, classroom, reading_of(deck))
    [part] = homework["parts"]
    refused = await _practise(api, classroom, deck, homework, part["id"], options={"any": True})
    assert refused["status"] == "rejected" and "settings" in refused["reason"]
