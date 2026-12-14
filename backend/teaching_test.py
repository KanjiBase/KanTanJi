"""End-to-end check of roles, classrooms, tests and homework.

    KANTANJI_DATABASE_URL=postgresql+asyncpg://... python teaching_test.py
"""

from __future__ import annotations

# First: sets up the scratch KanjiBase and switches off the background sync
# before anything reads the settings.
from testlib import library_deck  # isort: skip

import asyncio
import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.security import hash_password
from app.db import models
from app.db.session import dispose_engine, session_scope
from app.main import app
from app.repositories.deck_repository import DeckRepository

#: The sample course's library deck, synced from KanjiBase (see testlib.py).
DECK = library_deck()

#: Fixed rather than random: re-importing a slug replaces that deck, so even a
#: run that dies mid-way leaves at most this one deck for the next run to clear.
LIBRARY_SLUG = "teaching-test-library"
ADMIN = f"admin_{uuid.uuid4().hex[:8]}"


def suffix() -> str:
    return uuid.uuid4().hex[:8]


def database(work) -> None:
    """Run one piece of database work on a loop of its own.

    Pooled asyncpg connections belong to the loop that opened them, so each of
    these blocks hands the pool back before the TestClient opens its own loop.
    """

    async def run() -> None:
        try:
            await work()
        finally:
            await dispose_engine()

    asyncio.run(run())


async def _create_admin() -> None:
    # Admin is never self-service — `POST /auth/register` rejects it — so the one
    # admin this test needs goes straight into the database, which is what
    # `python -m app.cli set-role` does.
    async with session_scope() as session:
        session.add(
            models.User(
                username=ADMIN,
                display_name="Teaching test admin",
                password_hash=hash_password("password123"),
                role=models.UserRole.admin,
            )
        )


async def _clean_up() -> None:
    """Remove the library deck and the admin account this test created.

    A leaked library deck is visible to everybody, which would break the other
    suites' "the library is untouched" assertions — and a leaked admin account is
    worse. The library section below runs inside a `try/finally` so this happens
    whether it passes or fails. (`atexit` cannot be used: CPython stops the
    thread pool before atexit handlers run, so asyncpg can no longer connect.)
    """
    async with session_scope() as session:
        decks = DeckRepository(session)
        row = await decks.get_by_slug(LIBRARY_SLUG)
        if row is not None:
            await decks.delete(row)

        record = await session.scalar(select(models.User).where(models.User.username == ADMIN))
        if record is not None:
            await session.delete(record)


database(_create_admin)


with TestClient(app) as client:

    def register(role: str) -> dict:
        name = f"{role}_{suffix()}"
        response = client.post(
            "/api/v1/auth/register",
            json={"username": name, "password": "password123", "role": role},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        return {
            "name": name,
            "role": body["user"]["role"],
            "id": body["user"]["id"],
            "auth": {"Authorization": f"Bearer {body['access_token']}"},
        }

    # ------------------------------------------------------------- roles --
    print("--- roles ---")
    teacher = register("teacher")
    student = register("student")
    other_teacher = register("teacher")
    print(f"registered {teacher['name']} ({teacher['role']}) and {student['name']} ({student['role']})")
    assert teacher["role"] == "teacher" and student["role"] == "student"

    assert client.get("/api/v1/auth/me", headers=student["auth"]).json()["role"] == "student"

    # A student cannot run a class.
    denied = client.post("/api/v1/classrooms", json={"name": "Nope"}, headers=student["auth"])
    print(f"student creating a class -> {denied.status_code}: {denied.json()['detail']}")
    assert denied.status_code == 403

    # Admin is never self-service: it is granted out of band with the CLI.
    sneaky = client.post(
        "/api/v1/auth/register",
        json={"username": f"sneak_{suffix()}", "password": "password123", "role": "admin"},
    )
    print(f"self-registering as admin -> {sneaky.status_code}")
    assert sneaky.status_code == 422, sneaky.text

    # -------------------------------------------------------- classrooms --
    print("\n--- classrooms ---")
    created = client.post(
        "/api/v1/classrooms",
        json={"name": "  Japanese 101  ", "description": "First year"},
        headers=teacher["auth"],
    )
    assert created.status_code == 201, created.text
    classroom = created.json()
    code = classroom["join_code"]
    print(f"created {classroom['name']!r} with join code {code}")
    assert classroom["name"] == "Japanese 101" and code

    # The join code is a secret: only the teacher ever sees it.
    joined = client.post(
        "/api/v1/classrooms/join", json={"join_code": code.lower()}, headers=student["auth"]
    )
    assert joined.status_code == 200, joined.text
    assert joined.json()["join_code"] is None, "students must not see the join code"
    print("student joined (code matched case-insensitively), and cannot see the code")

    again = client.post(
        "/api/v1/classrooms/join", json={"join_code": code}, headers=student["auth"]
    )
    assert again.status_code == 400, again.text
    assert client.post(
        "/api/v1/classrooms/join", json={"join_code": "ZZZZZZ"}, headers=student["auth"]
    ).status_code == 400

    detail = client.get(f"/api/v1/classrooms/{classroom['id']}", headers=teacher["auth"]).json()
    print(f"members: {[m['username'] for m in detail['members']]}")
    assert len(detail["members"]) == 1

    # Another teacher cannot see or touch it.
    assert client.get(
        f"/api/v1/classrooms/{classroom['id']}", headers=other_teacher["auth"]
    ).status_code == 404
    assert client.patch(
        f"/api/v1/classrooms/{classroom['id']}", json={"name": "Hijacked"},
        headers=other_teacher["auth"],
    ).status_code == 404
    print("another teacher gets 404 for both reading and editing")

    # ------------------------------------------------------ deck sharing --
    print("\n--- deck sharing ---")
    full_deck = client.get(f"/api/v1/decks/{DECK}").json()
    kanji_pick = [full_deck["entries"][0]["kanji"], full_deck["entries"][1]["kanji"]]
    teacher_deck = client.post(
        "/api/v1/decks/custom",
        json={"title": "Week 1 words", "source_deck_id": DECK, "kanji": kanji_pick, "vocab_ids": []},
        headers=teacher["auth"],
    )
    assert teacher_deck.status_code == 201, teacher_deck.text
    deck_id = teacher_deck.json()["deck"]["id"]

    # Before sharing the student cannot see it.
    assert client.get(f"/api/v1/decks/{deck_id}", headers=student["auth"]).status_code == 404
    shared = client.put(
        f"/api/v1/classrooms/{classroom['id']}/decks/{deck_id}", headers=teacher["auth"]
    )
    assert shared.status_code == 204, shared.text
    assert client.get(f"/api/v1/decks/{deck_id}", headers=student["auth"]).status_code == 200
    student_decks = {d["id"] for d in client.get("/api/v1/decks", headers=student["auth"]).json()["decks"]}
    assert deck_id in student_decks
    print("after sharing, the deck appears in the student's deck list")

    # ...but they still cannot edit or delete it.
    assert client.patch(
        f"/api/v1/decks/custom/{deck_id}", json={"title": "Mine now"}, headers=student["auth"]
    ).status_code == 400
    assert client.delete(f"/api/v1/decks/{deck_id}", headers=student["auth"]).status_code == 404
    print("a shared deck is read-only for students")

    # ...and the deck list has to *say* so, or the client cannot know. This is
    # the bug that put an Edit button on a classmate's deck: `is_custom` means
    # "not a library deck", which is true for a shared deck too.
    listing = {d["id"]: d for d in client.get("/api/v1/decks", headers=student["auth"]).json()["decks"]}
    theirs = listing[deck_id]
    assert theirs["is_custom"] is True, "it is not a library deck"
    assert theirs["is_owner"] is False, "but it is not the student's"
    assert theirs["can_edit"] is False, "so the builder must not offer to open it"
    assert theirs["can_be_source"] is False, "a custom deck owns no rows to select from"
    print("the student's listing marks it visible but not editable")

    # The teacher's own copy is editable, and their own import can be a source.
    mine = {d["id"]: d for d in client.get("/api/v1/decks", headers=teacher["auth"]).json()["decks"]}
    assert mine[deck_id]["can_edit"] is True and mine[deck_id]["is_owner"] is True
    assert mine[DECK]["can_be_source"] is True and mine[DECK]["can_edit"] is False
    print("the owner can edit it; the library deck can be a source but not edited")

    # Refusals never quote an internal id back at the reader.
    refused = client.get(f"/api/v1/decks/custom/{deck_id}", headers=student["auth"])
    assert refused.status_code == 404, refused.text
    assert deck_id not in refused.json()["detail"], refused.json()
    print(f"refusal reads: {refused.json()['detail']!r}")

    # One deck, several classes: sharing with a second class adds it there,
    # and the first class keeps it.
    second_class = client.post(
        "/api/v1/classrooms", json={"name": "Japanese 101 B"}, headers=teacher["auth"]
    ).json()
    classmate = register("student")
    assert client.post(
        "/api/v1/classrooms/join", json={"join_code": second_class["join_code"]}, headers=classmate["auth"]
    ).status_code == 200
    for _ in range(2):  # sharing twice changes nothing
        again = client.put(
            f"/api/v1/classrooms/{second_class['id']}/decks/{deck_id}", headers=teacher["auth"]
        )
        assert again.status_code == 204, again.text
    first_ids = client.get(f"/api/v1/classrooms/{classroom['id']}", headers=teacher["auth"]).json()["deck_ids"]
    second_ids = client.get(f"/api/v1/classrooms/{second_class['id']}", headers=teacher["auth"]).json()["deck_ids"]
    assert deck_id in first_ids and second_ids == [deck_id], (first_ids, second_ids)
    for who in (student, classmate):
        assert client.get(f"/api/v1/decks/{deck_id}", headers=who["auth"]).status_code == 200
    assert [d["id"] for d in client.get("/api/v1/decks", headers=teacher["auth"]).json()["decks"]].count(deck_id) == 1
    print("shared with a second class: both classes have it, the teacher lists it once")

    # Unsharing takes it from that class only.
    assert client.delete(
        f"/api/v1/classrooms/{second_class['id']}/decks/{deck_id}", headers=teacher["auth"]
    ).status_code == 204
    assert client.get(f"/api/v1/decks/{deck_id}", headers=classmate["auth"]).status_code == 404
    assert client.get(f"/api/v1/decks/{deck_id}", headers=student["auth"]).status_code == 200
    assert client.delete(
        f"/api/v1/classrooms/{second_class['id']}/decks/{deck_id}", headers=teacher["auth"]
    ).status_code == 400, "it is no longer shared there"
    # Another teacher cannot share it into their own class.
    other_class = client.post(
        "/api/v1/classrooms", json={"name": "Not yours"}, headers=other_teacher["auth"]
    ).json()
    assert client.put(
        f"/api/v1/classrooms/{other_class['id']}/decks/{deck_id}", headers=other_teacher["auth"]
    ).status_code == 400
    assert client.delete(f"/api/v1/classrooms/{second_class['id']}", headers=teacher["auth"]).status_code == 204
    assert client.delete(f"/api/v1/classrooms/{other_class['id']}", headers=other_teacher["auth"]).status_code == 204
    print("unshared from one class: the other keeps it; nobody else can share it")

    # They can practise it.
    practice = client.post(
        "/api/v1/quiz/sessions",
        json={"deck_id": deck_id, "question_count": 3},
        headers=student["auth"],
    )
    assert practice.status_code == 201, practice.text
    print(f"student practised the shared deck: {len(practice.json()['questions'])} questions")

    # A teacher's own import, shared with the class, can be one of a student's
    # sources. Unshared, it stops contributing; shared again, it is back.
    handout = client.post(
        "/api/v1/decks/import",
        json={"slug": "handout", "title": "Handout", "entries": [
            {"kanji": "鬱", "vocab": [{"tango": "鬱<うつ>", "imi": "gloom"}]},
        ]},
        headers=teacher["auth"],
    ).json()["deck"]["id"]
    assert client.put(
        f"/api/v1/classrooms/{classroom['id']}/decks/{handout}", headers=teacher["auth"]
    ).status_code == 204
    combined = client.post(
        "/api/v1/decks/custom",
        json={"title": "Mine", "sources": [
            {"deck_id": DECK, "kanji": [kanji_pick[0]]},
            {"deck_id": handout, "kanji": ["鬱"]},
        ]},
        headers=student["auth"],
    )
    assert combined.status_code == 201, combined.text
    combined_id = combined.json()["deck"]["id"]

    def combined_kanji() -> list[str]:
        deck = client.get(f"/api/v1/decks/{combined_id}", headers=student["auth"]).json()
        return [entry["kanji"] for entry in deck["entries"]]

    assert combined_kanji() == [kanji_pick[0], "鬱"]
    assert client.delete(
        f"/api/v1/classrooms/{classroom['id']}/decks/{handout}", headers=teacher["auth"]
    ).status_code == 204
    assert combined_kanji() == [kanji_pick[0]], "an unshared deck no longer contributes"
    assert client.put(
        f"/api/v1/classrooms/{classroom['id']}/decks/{handout}", headers=teacher["auth"]
    ).status_code == 204
    assert combined_kanji() == [kanji_pick[0], "鬱"]
    print("a student's deck can draw on a deck shared with the class; unshared, that part goes quiet")

    # Before deleting it, the owner is told what uses the deck.
    handout_hw = client.post(
        f"/api/v1/classrooms/{classroom['id']}/assignments",
        json={"title": "Handout drill", "kind": "deck_practice", "deck_id": handout,
              "mode": "tango_to_imi", "question_count": 1},
        headers=teacher["auth"],
    )
    assert handout_hw.status_code == 201, handout_hw.text
    handout_hw = handout_hw.json()
    usage = client.get(f"/api/v1/decks/{handout}/usage", headers=teacher["auth"])
    assert usage.status_code == 200, usage.text
    assert usage.json() == {
        "classes": [classroom["name"]],
        "custom_decks": [],
        "custom_decks_deleted": [],
        "others_custom_decks": 1,
        "others_custom_decks_deleted": 0,
        "homework": ["Handout drill"],
        "answers": 0,
    }, usage.json()
    assert client.get(f"/api/v1/decks/{handout}/usage", headers=student["auth"]).status_code == 404
    assert client.delete(f"/api/v1/decks/{handout}", headers=teacher["auth"]).status_code == 204
    assert combined_kanji() == [kanji_pick[0]], "a deleted source drops out of the student's deck"
    kept = next(a for a in client.get("/api/v1/assignments", headers=teacher["auth"]).json()["assignments"] if a["id"] == handout_hw["id"])
    assert kept["deck_id"] is None, "the homework stays, without its deck"
    started = client.post(f"/api/v1/assignments/{handout_hw['id']}/attempts", headers=student["auth"])
    assert started.status_code == 400 and "deleted" in started.json()["detail"], started.text
    assert client.delete(f"/api/v1/assignments/{handout_hw['id']}", headers=teacher["auth"]).status_code == 204
    print("usage before deleting: the class, a student's deck, the homework; after: the student's deck "
          f"loses that part, the homework stays but says why it cannot be done ({started.json()['detail']})")
    assert client.delete(f"/api/v1/decks/{combined_id}", headers=student["auth"]).status_code == 204

    # ------------------------------------------------------------- tests --
    print("\n--- custom tests ---")
    test_payload = {
        "title": "Week 1 check",
        "description": "Numbers and days",
        "classroom_ids": [classroom["id"]],
        # No deadline, so answers shown on closing would be refused (checked below).
        "results_shown": "after_submit",
        "questions": [
            {
                "answer_type": "choice",
                "prompt": "一年生",
                "points": 2,
                "options": [
                    {"text": "first-year student", "is_correct": True},
                    {"text": "one day"},
                    {"text": "January"},
                ],
            },
            {
                "answer_type": "text",
                "prompt": "学生",
                "prompt_note": "Write the reading in hiragana",
                "expected_text": "がくせい",
                "points": 1,
            },
        ],
    }
    made = client.post("/api/v1/tests", json=test_payload, headers=teacher["auth"])
    assert made.status_code == 201, made.text
    test = made.json()
    print(f"created test {test['title']!r}: {test['question_count']} questions, {test['total_points']} points")
    assert test["total_points"] == 3.0
    assert test["classroom_ids"] == [classroom["id"]]
    assert test["classroom_names"] == [classroom["name"]]
    assert test["available_from"] is None, "no time set means open straight away"

    # A student may see the paper but never the answer key.
    as_student = client.get(f"/api/v1/tests/{test['id']}", headers=student["auth"])
    assert as_student.status_code == 200, as_student.text
    student_view = as_student.json()
    assert all(q["expected_text"] is None for q in student_view["questions"])
    assert all(o["is_correct"] is None for q in student_view["questions"] for o in q["options"])
    print("students see the questions with the answer key stripped")
    assert client.get(f"/api/v1/tests/{test['id']}", headers=other_teacher["auth"]).status_code == 404

    for bad, why in [
        ({**test_payload, "questions": []}, "no questions"),
        (
            {**test_payload, "questions": [{"answer_type": "text", "prompt": "x"}]},
            "text question with no expected answer",
        ),
        (
            {
                **test_payload,
                "questions": [
                    {"answer_type": "choice", "prompt": "x", "options": [{"text": "only one"}]}
                ],
            },
            "choice question with one option",
        ),
        (
            {
                **test_payload,
                "questions": [
                    {
                        "answer_type": "choice",
                        "prompt": "x",
                        "options": [{"text": "a"}, {"text": "b"}],
                    }
                ],
            },
            "no correct option marked",
        ),
    ]:
        response = client.post("/api/v1/tests", json=bad, headers=teacher["auth"])
        assert response.status_code in (400, 422), (why, response.status_code)
        print(f"rejected ({why})")

    # ------------------------------------------------- templates & timing --
    print()
    print("--- templates, many classes, availability ---")
    second = client.post(
        "/api/v1/classrooms", json={"name": "Japanese 102"}, headers=teacher["auth"]
    ).json()

    # A test with no classes is a template: the teacher keeps it, nobody sits it.
    template = client.post(
        "/api/v1/tests",
        json={
            "title": "Reusable template",
            "classroom_ids": [],
            "questions": test_payload["questions"],
        },
        headers=teacher["auth"],
    )
    assert template.status_code == 201, template.text
    template = template.json()
    assert template["classroom_ids"] == [], "a template belongs to no class"
    print(f"saved template {template['title']!r}")

    # One test, two classes.
    both = client.patch(
        f"/api/v1/tests/{test['id']}",
        json={"classroom_ids": [classroom["id"], second["id"]]},
        headers=teacher["auth"],
    )
    assert both.status_code == 200, both.text
    assert set(both.json()["classroom_ids"]) == {classroom["id"], second["id"]}
    print(f"set for {len(both.json()['classroom_ids'])} classes: {both.json()['classroom_names']}")

    # A teacher cannot set a test for someone else's class.
    stolen = client.patch(
        f"/api/v1/tests/{test['id']}",
        json={"classroom_ids": [classroom["id"]]},
        headers=other_teacher["auth"],
    )
    assert stolen.status_code == 404, stolen.text

    # The student sees it, and the template is invisible to them.
    available = client.get("/api/v1/tests/available", headers=student["auth"])
    assert available.status_code == 200, available.text
    visible = {item["id"]: item for item in available.json()}
    assert test["id"] in visible, "a test set for my class shows up"
    assert template["id"] not in visible, "a template is not a student's business"
    assert visible[test["id"]]["is_open"] is True
    assert all(
        option["is_correct"] is None
        for item in available.json()
        for question in item["questions"]
        for option in question["options"]
    ), "the answer key never reaches a student"
    print(f"student sees {len(visible)} test(s); template hidden; answer key stripped")

    # Lock it behind a time in the future.
    later = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    client.patch(
        f"/api/v1/tests/{test['id']}", json={"available_from": later}, headers=teacher["auth"]
    )
    closed = {item["id"]: item for item in client.get(
        "/api/v1/tests/available", headers=student["auth"]
    ).json()}
    assert closed[test["id"]]["is_open"] is False, "not open yet"
    blocked = client.post(f"/api/v1/tests/{test['id']}/attempts", headers=student["auth"])
    print(f"starting a test before it opens -> {blocked.status_code}: {blocked.json()['detail']}")
    assert blocked.status_code == 400

    # Move it into the past and it becomes answerable.
    earlier = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    client.patch(
        f"/api/v1/tests/{test['id']}", json={"available_from": earlier}, headers=teacher["auth"]
    )
    attempt = client.post(f"/api/v1/tests/{test['id']}/attempts", headers=student["auth"])
    assert attempt.status_code == 201, attempt.text
    sitting = attempt.json()
    print(f"student started the test: {len(sitting['questions'])} questions")

    # A test is handed in as a whole paper. Nothing about correctness comes
    # back before that — which is what lets the student change their mind.
    answers = [
        (
            {"question_id": q["id"], "option_id": q["options"][0]["id"]}
            if q["answer_type"] == "choice"
            else {"question_id": q["id"], "text": "がくせい"}
        )
        for q in sitting["questions"]
    ]
    handed_in = client.post(
        f"/api/v1/quiz/sessions/{sitting['id']}/submit",
        json={"answers": answers},
        headers=student["auth"],
    )
    assert handed_in.status_code == 200, handed_in.text
    marked = handed_in.json()
    assert marked["progress"]["finished"] is True
    assert len(marked["results"]) == len(sitting["questions"])
    # Only now does the key come back.
    assert any(r["correct_option_id"] for r in marked["results"]), marked["results"]
    print(f"handed in: {marked['progress']['score']}/{marked['progress']['max_score']}")

    # Handing the same paper in twice must not score twice.
    again = client.post(
        f"/api/v1/quiz/sessions/{sitting['id']}/submit",
        json={"answers": answers},
        headers=student["auth"],
    )
    print(f"resubmitting -> {again.status_code}: {again.json()['detail']}")
    assert again.status_code == 400

    last = {"progress": marked["progress"]}

    # The attempt is recorded against the test, not against any homework.
    after = {item["id"]: item for item in client.get(
        "/api/v1/tests/available", headers=student["auth"]
    ).json()}
    assert after[test["id"]]["attempts"] == 1, after[test["id"]]
    assert after[test["id"]]["best_score"] is not None
    print(
        f"recorded: {after[test['id']]['attempts']} attempt, "
        f"best {after[test['id']]['best_score']}/{after[test['id']]['total_points']}"
    )

    # An outsider cannot start it even knowing the id.
    outsider = client.post(f"/api/v1/tests/{test['id']}/attempts", headers=other_teacher["auth"])
    assert outsider.status_code == 404, outsider.text
    print("a non-member cannot start it")

    # ...and the teacher sees who has sat it, the same way they see homework.
    owned = {item["id"]: item for item in client.get("/api/v1/tests", headers=teacher["auth"]).json()}
    mine = owned[test["id"]]
    assert mine["sat_count"] == 1, mine
    assert mine["class_size"] >= 1
    standing = mine["results"][0]
    assert standing["display_name"] == student["name"]
    assert standing["attempts"] == 1 and standing["best_score"] == marked["progress"]["score"]
    print(
        f"teacher sees {mine['sat_count']}/{mine['class_size']} sat; "
        f"{standing['display_name']} best {standing['best_score']}/{standing['max_score']}"
    )

    # A second, worse attempt must not lower the standing.
    retake = client.post(f"/api/v1/tests/{test['id']}/attempts", headers=student["auth"]).json()
    client.post(
        f"/api/v1/quiz/sessions/{retake['id']}/submit",
        json={
            "answers": [
                {"question_id": q["id"], "text": "まちがい"}
                for q in retake["questions"]
                if q["answer_type"] == "text"
            ]
        },
        headers=student["auth"],
    )
    after_retake = {item["id"]: item for item in client.get("/api/v1/tests", headers=teacher["auth"]).json()}
    again_standing = after_retake[test["id"]]["results"][0]
    assert again_standing["attempts"] == 2
    assert again_standing["best_score"] == standing["best_score"], "the best attempt stands"
    print(f"after a worse retake: {again_standing['attempts']} attempts, best still {again_standing['best_score']}")

    # The template nobody sat reports an empty sheet rather than missing fields.
    assert owned[template["id"]]["results"] == []
    assert owned[template["id"]]["class_size"] == 0

    # A student must never see the results sheet.
    assert client.get("/api/v1/tests", headers=student["auth"]).status_code == 403

    # ------------------------------------------------ the paper read back --
    print()
    print("--- notes on wrong options, and the paper read back ---")
    noted = client.post(
        "/api/v1/tests",
        json={
            "title": "Notes",
            "classroom_ids": [classroom["id"]],
            "results_shown": "after_submit",
            "questions": [
                {
                    "answer_type": "choice",
                    "prompt": "一年生",
                    "options": [
                        {"text": "first-year student", "is_correct": True},
                        {"text": "one day", "note": "  That is 一日, いちにち.  "},
                        {"text": "January"},
                    ],
                },
                {"answer_type": "text", "prompt": "学生", "expected_text": "がくせい"},
            ],
        },
        headers=teacher["auth"],
    )
    assert noted.status_code == 201, noted.text
    noted = noted.json()
    notes = [o["note"] for o in noted["questions"][0]["options"]]
    assert notes == ["", "That is 一日, いちにち.", ""], notes
    # A note says which options are wrong: part of the key, kept from students.
    hidden = client.get(f"/api/v1/tests/{noted['id']}", headers=student["auth"]).json()
    assert all(o["note"] is None for q in hidden["questions"] for o in q["options"]), hidden
    print(f"the teacher's note is kept ({notes[1]!r}), and hidden from a student before they hand in")

    paper = client.post(f"/api/v1/tests/{noted['id']}/attempts", headers=student["auth"]).json()
    assert all("note" not in o for q in paper["questions"] for o in q["options"]), "nor while sitting it"
    choice, typed = paper["questions"]
    one_day = next(o for o in choice["options"] if o["text"] == "one day")
    handed = client.post(
        f"/api/v1/quiz/sessions/{paper['id']}/submit",
        json={"answers": [
            {"question_id": choice["id"], "option_id": one_day["id"]},
            {"question_id": typed["id"], "text": "かくせい"},  # the ゛ left out
        ]},
        headers=student["auth"],
    ).json()
    review = handed["review"]
    assert [q["prompt"] for q in review] == ["一年生", "学生"], review
    picked = review[0]
    assert picked["picked_option_id"] == one_day["id"] and picked["score"] == 0 and not picked["is_correct"]
    assert [o["text"] for o in picked["options"]] == [o["text"] for o in choice["options"]], "as the student saw them"
    by_text = {o["text"]: o for o in picked["options"]}
    assert by_text["first-year student"]["is_correct"] and by_text["one day"]["note"] == notes[1]
    assert picked["mistakes"] == ["other_choice"], picked
    written = review[1]
    assert written["typed"] == "かくせい" and written["expected_text"] == "がくせい" and written["score"] == 0.5
    assert written["mistakes"] == ["dakuten"], written
    assert any(cell["status"] != "match" for cell in written["diff"]), written["diff"]
    print(f"handed in: the paper comes back with the answers, the right ones and the note; "
          f"mistakes {picked['mistakes']} and {written['mistakes']} (the statistics' kinds)")

    # The same paper, later, from the results page, newest first.
    mine = client.get(f"/api/v1/tests/{noted['id']}/my-results", headers=student["auth"])
    assert mine.status_code == 200, mine.text
    mine = mine.json()
    assert mine["title"] == "Notes" and len(mine["attempts"]) == 1
    assert mine["attempts"][0]["questions"] == review
    assert mine["attempts"][0]["score"] == handed["progress"]["score"]

    # Editing the test rewrites its questions; the paper as sat stays.
    client.patch(
        f"/api/v1/tests/{noted['id']}",
        json={"questions": [{"answer_type": "text", "prompt": "先生", "expected_text": "せんせい"}]},
        headers=teacher["auth"],
    )
    kept = client.get(f"/api/v1/tests/{noted['id']}/my-results", headers=student["auth"]).json()
    assert kept["attempts"][0]["questions"] == review, "an edit must not change what was sat"
    print("read back later from /my-results, unchanged after the teacher rewrote the test")

    # Only your own: outside the class there is nothing to see.
    assert client.get(f"/api/v1/tests/{noted['id']}/my-results", headers=classmate["auth"]).status_code == 404
    assert client.get(f"/api/v1/tests/{uuid.uuid4()}/my-results", headers=student["auth"]).status_code == 404
    print("someone outside the class gets a 404")

    # ------------------------------- a limit on attempts, answers released --
    print()
    print("--- a limit on attempts, and when answers are shown ---")

    def backdate(model, row_id: str, minutes: int) -> None:
        """Put a deadline this many minutes in the past, straight in the table:
        the API refuses a deadline that has already gone."""

        async def write() -> None:
            async with session_scope() as session:
                await session.execute(
                    update(model)
                    .where(model.id == uuid.UUID(row_id))
                    .values(due_at=datetime.now(timezone.utc) - timedelta(minutes=minutes))
                )

        client.portal.call(write)

    one_question = [{"answer_type": "text", "prompt": "学生", "expected_text": "がくせい"}]

    def new_test(**fields):
        return client.post(
            "/api/v1/tests",
            json={"title": "Release", "classroom_ids": [classroom["id"]], "questions": one_question, **fields},
            headers=teacher["auth"],
        )

    def start(path: str) -> dict:
        paper = client.post(path, headers=student["auth"])
        assert paper.status_code == 201, paper.text
        return paper.json()

    def hand_in(paper: dict, answer: str = "がくせい"):
        return client.post(
            f"/api/v1/quiz/sessions/{paper['id']}/submit",
            json={"answers": [{"question_id": paper["questions"][0]["id"], "text": answer}]},
            headers=student["auth"],
        )

    def listed_test(test_id: str) -> dict:
        tests = client.get("/api/v1/tests/available", headers=student["auth"]).json()
        return next(item for item in tests if item["id"] == test_id)

    # Answers shown on closing is the default, and it needs a deadline: one
    # forgotten is refused, so the teacher is told rather than the answers
    # never coming out.
    forgot = new_test()
    assert forgot.status_code == 400 and "deadline" in forgot.json()["detail"], forgot.text
    print(f"the default, on closing, with no deadline: refused ({forgot.json()['detail']})")
    no_limit = new_test(results_shown="after_last_attempt")
    assert no_limit.status_code == 400 and "limit" in no_limit.json()["detail"], no_limit.text
    print(f"after the last attempt, with no limit: refused ({no_limit.json()['detail']})")
    assert new_test(results_shown="after_submit", max_attempts=0).status_code == 422
    kept = client.post(
        "/api/v1/tests",
        json={"title": "Release template", "classroom_ids": [], "questions": one_question},
        headers=teacher["auth"],
    )
    assert kept.status_code == 201 and kept.json()["results_shown"] == "on_close", kept.text
    print("a template needs no deadline: nobody sits it, and its copies are checked")

    # After the last attempt, two allowed.
    two = new_test(results_shown="after_last_attempt", max_attempts=2)
    assert two.status_code == 201, two.text
    two = two.json()
    assert two["max_attempts"] == 2 and two["results_shown"] == "after_last_attempt"
    assert listed_test(two["id"])["release"] == {
        "rule": "after_last_attempt", "shown": False, "shown_at": None,
        "max_attempts": 2, "attempts_used": 0,
    }
    first = hand_in(start(f"/api/v1/tests/{two['id']}/attempts"), "かくせい").json()
    assert first["results"] == [] and first["review"] == [], "nothing question by question"
    assert first["progress"]["score"] == 0.5, "the score is given"
    assert first["release"]["shown"] is False and first["release"]["attempts_used"] == 1
    mine = client.get(f"/api/v1/tests/{two['id']}/my-results", headers=student["auth"]).json()
    assert mine["attempts"][0]["questions"] == [] and mine["attempts"][0]["score"] == 0.5
    assert mine["release"]["shown"] is False
    print("first of two attempts: the score, and no paper in the marks or on the results page")
    last = hand_in(start(f"/api/v1/tests/{two['id']}/attempts")).json()
    assert last["release"]["shown"] is True and last["review"] and last["results"], last
    mine = client.get(f"/api/v1/tests/{two['id']}/my-results", headers=student["auth"]).json()
    assert [len(item["questions"]) for item in mine["attempts"]] == [1, 1], mine
    print("the last attempt brings both papers out")
    over = client.post(f"/api/v1/tests/{two['id']}/attempts", headers=student["auth"])
    assert over.status_code == 400 and "all 2 attempts" in over.json()["detail"], over.text
    assert listed_test(two["id"])["release"]["attempts_used"] == 2
    print(f"a third is refused ({over.json()['detail']})")

    # Papers started side by side cannot get past the limit either.
    once = new_test(results_shown="after_submit", max_attempts=1).json()
    side_a = start(f"/api/v1/tests/{once['id']}/attempts")
    side_b = start(f"/api/v1/tests/{once['id']}/attempts")
    assert hand_in(side_a).status_code == 200
    beyond = hand_in(side_b)
    assert beyond.status_code == 400 and "all 1 attempt " in beyond.json()["detail"], beyond.text
    print("two papers started at once, one attempt allowed: the second is refused at hand-in")

    # On closing: the answers come out at the deadline plus the time a paper
    # already under way has to be handed in, and no paper comes in after that.
    due = datetime.now(timezone.utc) + timedelta(days=1)
    closing = new_test(due_at=due.isoformat()).json()
    assert closing["results_shown"] == "on_close"
    sat = hand_in(start(f"/api/v1/tests/{closing['id']}/attempts")).json()
    assert sat["review"] == [] and sat["release"]["shown"] is False
    shown_at = datetime.fromisoformat(sat["release"]["shown_at"])
    assert abs(shown_at - due - timedelta(minutes=30)) < timedelta(seconds=1), (shown_at, due)
    under_way = [start(f"/api/v1/tests/{closing['id']}/attempts") for _ in range(2)]
    backdate(models.Test, closing["id"], 10)
    assert hand_in(under_way[0]).status_code == 200, "ten minutes after closing: still handed in"
    mine = client.get(f"/api/v1/tests/{closing['id']}/my-results", headers=student["auth"]).json()
    assert mine["release"]["shown"] is False and all(not item["questions"] for item in mine["attempts"])
    backdate(models.Test, closing["id"], 31)
    mine = client.get(f"/api/v1/tests/{closing['id']}/my-results", headers=student["auth"]).json()
    assert mine["release"]["shown"] is True and all(item["questions"] for item in mine["attempts"])
    too_late = hand_in(under_way[1])
    assert too_late.status_code == 400 and "answers are out" in too_late.json()["detail"], too_late.text
    print("on closing: hidden until 30 minutes after the deadline, a paper under way handed in "
          "inside them, refused after; then both papers come out")

    # Homework closes at its own deadline, so one setting such a test needs one.
    homework_path = f"/api/v1/classrooms/{classroom['id']}/assignments"
    hw_test = new_test(due_at=due.isoformat()).json()
    undated = client.post(
        homework_path, json={"title": "Release homework", "kind": "test", "test_id": hw_test["id"]},
        headers=teacher["auth"],
    )
    assert undated.status_code == 400 and "needs a deadline" in undated.json()["detail"], undated.text
    hw_due = datetime.now(timezone.utc) + timedelta(days=2)
    homework = client.post(
        homework_path,
        json={"title": "Release homework", "kind": "test", "test_id": hw_test["id"], "due_at": hw_due.isoformat()},
        headers=teacher["auth"],
    )
    assert homework.status_code == 201, homework.text
    homework = homework.json()
    assert homework["results_shown"] == "on_close" and homework["max_attempts"] is None
    cleared = client.patch(
        f"/api/v1/assignments/{homework['id']}", json={"clear_due_at": True}, headers=teacher["auth"]
    )
    assert cleared.status_code == 400, cleared.text
    print(f"homework setting it needs a deadline of its own ({undated.json()['detail']})")

    mine = next(
        item for item in client.get("/api/v1/assignments", headers=student["auth"]).json()["assignments"]
        if item["id"] == homework["id"]
    )
    assert mine["release"]["shown"] is False
    assert abs(datetime.fromisoformat(mine["release"]["shown_at"]) - hw_due - timedelta(minutes=30)) < timedelta(seconds=1)
    done = hand_in(start(f"/api/v1/assignments/{homework['id']}/attempts")).json()
    assert done["review"] == [] and done["release"]["shown"] is False
    backdate(models.Assignment, homework["id"], 31)
    papers = client.get(f"/api/v1/assignments/{homework['id']}/my-results", headers=student["auth"]).json()
    assert papers["release"]["shown"] is True and papers["attempts"][0]["questions"], papers
    late = client.post(f"/api/v1/assignments/{homework['id']}/attempts", headers=student["auth"])
    assert late.status_code == 400 and "started late" in late.json()["detail"], late.text
    print("homework: hidden until its own deadline (and the 30 minutes), then shown; "
          "no late start once answers are shown")

    # The limit counts each homework's attempts; a test may not switch to
    # "on closing" while homework with no deadline sets it.
    loose = new_test(results_shown="after_submit", max_attempts=1).json()
    open_ended = client.post(
        homework_path, json={"title": "Open-ended", "kind": "test", "test_id": loose["id"]},
        headers=teacher["auth"],
    )
    assert open_ended.status_code == 201, open_ended.text
    open_ended = open_ended.json()
    switched = client.patch(
        f"/api/v1/tests/{loose['id']}",
        json={"results_shown": "on_close", "due_at": due.isoformat()},
        headers=teacher["auth"],
    )
    assert switched.status_code == 400 and "Open-ended" in switched.json()["detail"], switched.text
    assert hand_in(start(f"/api/v1/assignments/{open_ended['id']}/attempts")).json()["release"]["shown"] is True
    again = client.post(f"/api/v1/assignments/{open_ended['id']}/attempts", headers=student["auth"])
    assert again.status_code == 400 and "all 1 attempt at this homework" in again.json()["detail"], again.text
    print("homework counts its own attempts against the test's limit; switching the test to "
          "'on closing' is refused while that homework has no deadline")

    for row in (two, once, closing, hw_test, loose, kept.json()):
        client.delete(f"/api/v1/tests/{row['id']}", headers=teacher["auth"])
    for row in (homework, open_ended):
        client.delete(f"/api/v1/assignments/{row['id']}", headers=teacher["auth"])

    # ------------------------------------- typed answers, several right --
    print()
    print("--- typed answers that accept more than one form ---")
    several = {
        "title": "Several right answers",
        "classroom_ids": [classroom["id"]],
        "results_shown": "after_submit",
        "questions": [
            {
                "answer_type": "text",
                "prompt": "student",
                "expected_text": "学生",
                "accept_kana": True,  # left for the server to work out
                "accepted_answers": [
                    {"text": "生徒"},
                    {"text": "   "},  # the editor's spare row
                    {"text": "生徒"},  # the same again
                    {"text": "（学|がく）せい", "is_pattern": True},
                ],
            },
            {
                "answer_type": "text",
                "prompt": "prvák",
                "expected_text": "first-year student",
                "accept_kana": True,  # no kanji, so nothing to do
                "accepted_answers": [
                    {"text": "(first[- ]year|freshman)( student)?", "is_pattern": True}
                ],
            },
        ],
    }
    made = client.post("/api/v1/tests", json=several, headers=teacher["auth"])
    assert made.status_code == 201, made.text
    several_test = made.json()
    kana_question, english_question = several_test["questions"]
    assert kana_question["kana_answer"] == "がくせい", kana_question
    assert [row["text"] for row in kana_question["accepted_answers"]] == ["生徒", "（学|がく）せい"]
    assert english_question["kana_answer"] is None
    print(
        f"saved: kana form {kana_question['kana_answer']}, "
        f"{len(kana_question['accepted_answers'])} more answers (blank and repeated rows dropped)"
    )

    as_student = client.get(f"/api/v1/tests/{several_test['id']}", headers=student["auth"]).json()
    for question in as_student["questions"]:
        assert question["kana_answer"] is None and question["accepted_answers"] == [], question
    print("students see none of the accepted answers")

    def sit(student_answers: dict[str, str]) -> dict[str, dict]:
        """Hand in one paper; the results keyed by prompt."""
        paper = client.post(
            f"/api/v1/tests/{several_test['id']}/attempts", headers=student["auth"]
        ).json()
        prompt_of = {q["id"]: q["prompt"]["surface"] for q in paper["questions"]}
        response = client.post(
            f"/api/v1/quiz/sessions/{paper['id']}/submit",
            json={
                "answers": [
                    {"question_id": qid, "text": student_answers[prompt]}
                    for qid, prompt in prompt_of.items()
                ]
            },
            headers=student["auth"],
        )
        assert response.status_code == 200, response.text
        return {prompt_of[r["question_id"]]: r for r in response.json()["results"]}

    # The answer box: kana for 学生 (romaji converts, an IME enters kanji), a
    # plain box for an answer in Latin letters, which kana would garble.
    paper = client.post(f"/api/v1/tests/{several_test['id']}/attempts", headers=student["auth"]).json()
    boxes = {q["prompt"]["surface"]: q["typed_input"] for q in paper["questions"]}
    assert boxes == {"student": "kana", "prvák": "text"}, boxes
    print(f"answer boxes: {boxes}")

    for kana_typed, english_typed, expected in [
        ("学生", "Freshman", (1.0, "学生", 1.0)),
        # The other kana is a mistake, in a test as in practice.
        ("ガクセイ", "first year student", (0.0, "学生", 1.0)),
        ("生徒", "First-Year", (1.0, "生徒", 1.0)),
        ("学せい", "second-year student", (1.0, "学生", 0.0)),
        ("がくせー", "first-year studnt", (0.5, "がくせい", 0.5)),
    ]:
        marked = sit({"student": kana_typed, "prvák": english_typed})
        kana_result, english_result = marked["student"], marked["prvák"]
        got = (kana_result["score"], kana_result["expected_text"], english_result["score"])
        print(f"{kana_typed} / {english_typed} -> {got}")
        assert got == expected, (kana_typed, english_typed, got)
        # A pattern is never shown as the right answer.
        for result in marked.values():
            assert "|" not in (result["expected_text"] or ""), result

    for bad, why in [
        ([{"text": "(がく", "is_pattern": True}], "a pattern that does not compile"),
        ([{"text": "がくせい|", "is_pattern": True}], "a pattern that matches an empty answer"),
    ]:
        payload = {
            **several,
            "questions": [{**several["questions"][0], "accepted_answers": bad}],
        }
        response = client.post("/api/v1/tests", json=payload, headers=teacher["auth"])
        assert response.status_code == 400, (why, response.text)
        print(f"rejected ({why}): {response.json()['detail']}")
    for question, why in [
        ({"expected_text": "鬱", "accept_kana": True}, "kana asked for, reading not known"),
        ({"accept_kana": True, "kana_answer": "学せい"}, "a kana form with kanji in it"),
    ]:
        payload = {
            **several,
            "questions": [{**several["questions"][0], "accepted_answers": [], **question}],
        }
        response = client.post("/api/v1/tests", json=payload, headers=teacher["auth"])
        assert response.status_code == 400, (why, response.text)
        print(f"rejected ({why}): {response.json()['detail']}")

    # A form the teacher typed is kept as typed.
    typed_kana = client.post(
        "/api/v1/tests",
        json={
            **several,
            "questions": [{**several["questions"][0], "kana_answer": "がくせい "}],
        },
        headers=teacher["auth"],
    )
    assert typed_kana.json()["questions"][0]["kana_answer"] == "がくせい", typed_kana.text

    # The editor's preview: the same grading, before anything is saved.
    def preview(**body) -> dict:
        response = client.post("/api/v1/tests/answer-preview", json=body, headers=teacher["auth"])
        assert response.status_code == 200, response.text
        return response.json()

    draft = {
        "expected_text": "学生",
        "accept_kana": True,
        "accepted_answers": [{"text": "(がく", "is_pattern": True}, {"text": "生徒"}],
    }
    shown = preview(**draft, sample="生徒")
    assert shown["has_kanji"] and shown["kana_form"] == "がくせい" and shown["guessed"] == []
    assert [p["index"] for p in shown["pattern_problems"]] == [0], shown
    assert shown["sample"] == {
        "credit": 1.0, "matched_by": "accepted", "matched_index": 1, "compared_with": "生徒"
    }, shown["sample"]
    assert preview(**draft, sample="がくせい")["sample"]["matched_by"] == "kana"
    # The preview grades as the paper will: the other kana is a mistake.
    assert preview(**draft, sample="ガクセイ")["sample"]["credit"] == 0.0
    near = preview(**draft, sample="がくせー")["sample"]
    assert near["credit"] == 0.5 and near["compared_with"] == "がくせい", near
    assert preview(**draft, sample="ねこ")["sample"]["credit"] == 0.0
    pattern = preview(
        expected_text="学生",
        accepted_answers=[{"text": "生徒"}, {"text": "(がく|学)(せい|生)", "is_pattern": True}],
        sample="がく生",
    )["sample"]
    assert pattern["matched_by"] == "pattern" and pattern["matched_index"] == 1, pattern
    print(f"preview: kana form {shown['kana_form']}, a broken pattern flagged, samples scored")

    # 天 is no word of its own in the course, so its reading is a guess; a
    # kanji the library does not have leaves no kana form at all.
    guess = preview(expected_text="天", accept_kana=True)
    assert guess["kana_form"] == "てん" and guess["guessed"] == [
        {"character": "天", "reading": "てん"}
    ], guess
    unknown = preview(expected_text="鬱", accept_kana=True)
    assert unknown["kana_form"] is None and unknown["unknown"] == ["鬱"], unknown
    print("preview: a lone kanji's reading is flagged as a guess, an unknown one has none")

    refused = client.post(
        "/api/v1/tests/answer-preview", json={"expected_text": "学生"}, headers=student["auth"]
    )
    assert refused.status_code == 403, refused.status_code
    print("students cannot use the preview")

    # ---------------------------------------------------------- homework --
    print("\n--- homework ---")
    due = datetime.now(timezone.utc) + timedelta(days=7)
    homework = client.post(
        f"/api/v1/classrooms/{classroom['id']}/assignments",
        json={
            "title": "Week 1 test",
            "instructions": "You may retake this.",
            "kind": "test",
            "test_id": test["id"],
            "due_at": due.isoformat(),
            "min_pass_rate": 0.6,
        },
        headers=teacher["auth"],
    )
    assert homework.status_code == 201, homework.text
    assignment = homework.json()
    print(f"set {assignment['title']!r}, due {assignment['due_at']}, pass mark {assignment['min_pass_rate']:.0%}")
    assert assignment["class_size"] == 1 and assignment["passed_count"] == 0

    practice_hw = client.post(
        f"/api/v1/classrooms/{classroom['id']}/assignments",
        json={
            "title": "Daily drill",
            "kind": "deck_practice",
            "deck_id": deck_id,
            "mode": "tango_to_reading",
            "question_count": 4,
            "min_pass_rate": 0.5,
        },
        headers=teacher["auth"],
    )
    assert practice_hw.status_code == 201, practice_hw.text
    print(f"set a deck-practice assignment too: {practice_hw.json()['title']!r}")

    for bad, why in [
        ({"title": "x", "kind": "test", "test_id": str(uuid.uuid4())}, "someone else's test"),
        ({"title": "x", "kind": "deck_practice", "deck_id": deck_id, "mode": "nope"}, "bad mode"),
        (
            {"title": "x", "kind": "test", "test_id": test["id"],
             "due_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()},
            "deadline in the past",
        ),
    ]:
        response = client.post(
            f"/api/v1/classrooms/{classroom['id']}/assignments", json=bad, headers=teacher["auth"]
        )
        assert response.status_code in (400, 404, 422), (why, response.status_code)
        print(f"rejected ({why})")

    # A student sees their homework; a stranger sees none of it.
    mine = client.get("/api/v1/assignments", headers=student["auth"]).json()["assignments"]
    print(f"student sees {len(mine)} piece(s) of homework")
    assert len(mine) == 2
    assert all(item["submissions"] is None for item in mine), "students must not see the class list"
    assert client.get("/api/v1/assignments", headers=other_teacher["auth"]).json()["assignments"] == []

    # ------------------------------------------------------- an attempt --
    print("\n--- sitting the test ---")
    attempt = client.post(
        f"/api/v1/assignments/{assignment['id']}/attempts", headers=student["auth"]
    )
    assert attempt.status_code == 201, attempt.text
    paper = attempt.json()
    print(f"attempt {paper['id']}: {len(paper['questions'])} questions worth {paper['progress']['max_score']}")
    assert paper["assignment_id"] == assignment["id"]
    assert paper["progress"]["max_score"] == 3.0
    assert all(q["options"] == [] or len(q["options"]) >= 2 for q in paper["questions"])

    # Grading one answer at a time is refused for a test: that endpoint answers
    # with the correct option, so leaving it open would leak the key.
    leak = client.post(
        f"/api/v1/quiz/sessions/{paper['id']}/answers",
        json={"question_id": paper["questions"][0]["id"], "option_id": "x"},
        headers=student["auth"],
    )
    print(f"answering a test one question at a time -> {leak.status_code}: {leak.json()['detail']}")
    assert leak.status_code == 400

    # Answer everything correctly: pick the right option, type the right reading.
    answers = []
    for question in paper["questions"]:
        if question["answer_type"] == "choice":
            # The student view hides which is correct, so use the teacher's key.
            key = next(q for q in test["questions"] if q["id"] == question["id"])
            correct = next(o["id"] for o in key["options"] if o["is_correct"])
            answers.append({"question_id": question["id"], "option_id": correct})
        else:
            answers.append({"question_id": question["id"], "text": "がくせい"})
    response = client.post(
        f"/api/v1/quiz/sessions/{paper['id']}/submit",
        json={"answers": answers},
        headers=student["auth"],
    )
    assert response.status_code == 200, response.text
    result = response.json()

    print(f"final progress: {result['progress']}")
    assert result["progress"]["score"] == 3.0
    submission = result["submission"]
    print(f"filed: {submission['best_score']}/{submission['max_score']}, passed={submission['passed']}, late={submission['late']}")
    assert submission is not None and submission["passed"] is True and submission["late"] is False

    # The teacher now sees the class result.
    teacher_view = client.get(
        f"/api/v1/assignments/{assignment['id']}", headers=teacher["auth"]
    ).json()
    print(f"teacher sees {teacher_view['passed_count']}/{teacher_view['class_size']} passed")
    assert teacher_view["passed_count"] == 1
    assert teacher_view["submissions"][0]["display_name"] == student["name"]

    # A second, worse attempt must not lower the standing.
    retry = client.post(
        f"/api/v1/assignments/{assignment['id']}/attempts", headers=student["auth"]
    ).json()
    client.post(
        f"/api/v1/quiz/sessions/{retry['id']}/submit",
        json={
            "answers": [
                (
                    {"question_id": q["id"], "option_id": q["options"][0]["id"]}
                    if q["answer_type"] == "choice"
                    else {"question_id": q["id"], "text": "まちがい"}
                )
                for q in retry["questions"]
            ]
        },
        headers=student["auth"],
    )
    after = client.get(f"/api/v1/assignments/{assignment['id']}", headers=teacher["auth"]).json()
    standing = after["submissions"][0]
    print(f"after a worse retry: {standing['attempts']} attempts, best {standing['best_score']}, passed={standing['passed']}")
    assert standing["attempts"] == 2 and standing["best_score"] == 3.0 and standing["passed"] is True

    # Homework that sets a test keeps each paper too, newest first.
    papers = client.get(f"/api/v1/assignments/{assignment['id']}/my-results", headers=student["auth"])
    assert papers.status_code == 200, papers.text
    worse, best = papers.json()["attempts"]
    assert worse["score"] < best["score"] == 3.0
    assert all(q["is_correct"] and q["mistakes"] == [] for q in best["questions"]), best
    wrong_typed = next(q for q in worse["questions"] if q["answer_type"] == "text")
    assert wrong_typed["typed"] == "まちがい" and wrong_typed["mistakes"], wrong_typed
    assert client.get(
        f"/api/v1/assignments/{assignment['id']}/my-results", headers=classmate["auth"]
    ).status_code == 404
    print(f"homework set to a test: both papers read back ({best['score']} and {worse['score']}); "
          f"a wrong typed answer: {wrong_typed['mistakes']}")

    # An outsider cannot sit it.
    assert client.post(
        f"/api/v1/assignments/{assignment['id']}/attempts", headers=other_teacher["auth"]
    ).status_code == 404

    # ------------------------------- many classes, editing, history --
    print("\n--- homework for many classes, editing, attempt history ---")
    both_classes = client.post(
        "/api/v1/assignments",
        json={
            "title": "Shared drill",
            "classroom_ids": [second["id"], classroom["id"]],
            "kind": "test",
            "test_id": test["id"],
            "min_pass_rate": 0.5,
        },
        headers=teacher["auth"],
    )
    assert both_classes.status_code == 201, both_classes.text
    shared = both_classes.json()
    assert shared["classroom_names"] == sorted(
        [classroom["name"], second["name"]], key=str.lower
    ), shared["classroom_names"]
    print(f"set one piece of homework for {shared['classroom_names']}")

    nowhere = client.post(
        "/api/v1/assignments",
        json={"title": "x", "classroom_ids": [], "kind": "test", "test_id": test["id"]},
        headers=teacher["auth"],
    )
    assert nowhere.status_code == 400, nowhere.text
    print(f"homework for no class -> {nowhere.status_code}: {nowhere.json()['detail']}")

    # The student is in one of the two classes and is told only about that one.
    seen = {item["id"]: item for item in client.get(
        "/api/v1/assignments", headers=student["auth"]
    ).json()["assignments"]}
    assert seen[shared["id"]]["classroom_names"] == [classroom["name"]], seen[shared["id"]]
    tests_seen = {item["id"]: item for item in client.get(
        "/api/v1/tests/available", headers=student["auth"]
    ).json()}
    assert tests_seen[test["id"]]["classroom_names"] == [classroom["name"]]
    print("a student is told only about their own class, for homework and tests alike")

    # Everything can be changed: turn it into deck practice, change the deadline.
    deadline = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    edited = client.patch(
        f"/api/v1/assignments/{shared['id']}",
        json={
            "title": "Shared drill, revised",
            "kind": "deck_practice",
            "deck_id": deck_id,
            "mode": "tango_to_imi",
            "question_count": 6,
            "due_at": deadline,
            "min_pass_rate": 0.7,
        },
        headers=teacher["auth"],
    )
    assert edited.status_code == 200, edited.text
    edited = edited.json()
    assert edited["kind"] == "deck_practice" and edited["test_id"] is None
    assert edited["test_title"] is None and edited["deck_title"], edited
    assert edited["question_count"] == 6 and edited["min_pass_rate"] == 0.7
    print(f"edited into deck practice on {edited['deck_title']!r}, {edited['question_count']} questions")

    back = client.patch(
        f"/api/v1/assignments/{shared['id']}",
        json={"kind": "test", "test_id": test["id"], "clear_due_at": True},
        headers=teacher["auth"],
    ).json()
    assert back["kind"] == "test" and back["deck_id"] is None and back["mode"] is None
    assert back["test_title"] == test["title"] and back["due_at"] is None
    print("and back into the test, with the deadline cleared")

    # Taking a class away hides it from that class's students.
    narrowed = client.patch(
        f"/api/v1/assignments/{shared['id']}",
        json={"classroom_ids": [second["id"]]},
        headers=teacher["auth"],
    )
    assert narrowed.status_code == 200 and narrowed.json()["classroom_ids"] == [second["id"]]
    ids = {item["id"] for item in client.get(
        "/api/v1/assignments", headers=student["auth"]
    ).json()["assignments"]}
    assert shared["id"] not in ids
    print("moved to the other class only: the student no longer sees it")
    for body, why in [
        ({"classroom_ids": []}, "no class at all"),
        ({"kind": "deck_practice", "deck_id": deck_id, "mode": "nope"}, "an unknown exercise"),
    ]:
        refused = client.patch(
            f"/api/v1/assignments/{shared['id']}", json=body, headers=teacher["auth"]
        )
        assert refused.status_code == 400, (why, refused.text)
        print(f"edit refused ({why})")
    assert client.patch(
        f"/api/v1/assignments/{shared['id']}",
        json={"title": "mine now"},
        headers=other_teacher["auth"],
    ).status_code == 404
    client.patch(
        f"/api/v1/assignments/{shared['id']}",
        json={"classroom_ids": [classroom["id"], second["id"]]},
        headers=teacher["auth"],
    )

    # Every attempt, not just the best one, newest first.
    history = client.get(
        f"/api/v1/assignments/{assignment['id']}/attempts",
        params={"student_id": student["id"]},
        headers=teacher["auth"],
    )
    assert history.status_code == 200, history.text
    rows = history.json()
    assert len(rows) == 2, rows
    assert rows[0]["submitted_at"] >= rows[1]["submitted_at"]
    # Newest first. The scores depend on how the options were shuffled for each
    # sitting, so only the order of the two attempts is fixed.
    assert rows[0]["submitted_at"] > rows[1]["submitted_at"], rows
    print(f"homework history: {[(row['score'], row['passed']) for row in rows]}")
    test_history = client.get(
        f"/api/v1/tests/{test['id']}/attempts",
        params={"student_id": student["id"]},
        headers=teacher["auth"],
    ).json()
    assert len(test_history) == 2 and all(row["passed"] is None for row in test_history)
    print(f"test history: {[row['score'] for row in test_history]}")
    assert client.get(
        f"/api/v1/assignments/{assignment['id']}/attempts",
        params={"student_id": student["id"]},
        headers=student["auth"],
    ).status_code == 403
    assert client.get(
        f"/api/v1/tests/{test['id']}/attempts",
        params={"student_id": student["id"]},
        headers=other_teacher["auth"],
    ).status_code == 404
    print("only the author reads the history")

    # ------------------------------------------------- test deadlines --
    print("\n--- test deadlines ---")
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    for body, why in [
        ({"due_at": past}, "a deadline in the past"),
        (
            {
                "available_from": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
                "due_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            },
            "a deadline before it opens",
        ),
    ]:
        refused = client.patch(f"/api/v1/tests/{test['id']}", json=body, headers=teacher["auth"])
        assert refused.status_code == 400, (why, refused.text)
        print(f"refused ({why}): {refused.json()['detail']}")
    refused = client.post(
        "/api/v1/tests",
        json={**test_payload, "classroom_ids": [classroom["id"]], "due_at": past},
        headers=teacher["auth"],
    )
    assert refused.status_code == 400, refused.text

    # A deadline two seconds away, then wait for it.
    soon = datetime.now(timezone.utc) + timedelta(seconds=2)
    timed = client.patch(
        f"/api/v1/tests/{test['id']}", json={"due_at": soon.isoformat()}, headers=teacher["auth"]
    )
    assert timed.status_code == 200 and timed.json()["due_at"], timed.text
    listed = {item["id"]: item for item in client.get(
        "/api/v1/tests/available", headers=student["auth"]
    ).json()}
    assert listed[test["id"]]["is_closed"] is False and listed[test["id"]]["due_at"]
    time.sleep(2.5)
    listed = {item["id"]: item for item in client.get(
        "/api/v1/tests/available", headers=student["auth"]
    ).json()}
    assert listed[test["id"]]["is_closed"] is True
    late_start = client.post(f"/api/v1/tests/{test['id']}/attempts", headers=student["auth"])
    assert late_start.status_code == 400, late_start.text
    print(f"after the deadline: is_closed, and starting -> {late_start.json()['detail']}")

    # A passed deadline left alone does not block other edits; clearing reopens.
    renamed = client.patch(
        f"/api/v1/tests/{test['id']}", json={"title": test["title"]}, headers=teacher["auth"]
    )
    assert renamed.status_code == 200, renamed.text
    reopened = client.patch(
        f"/api/v1/tests/{test['id']}", json={"clear_due_at": True}, headers=teacher["auth"]
    )
    assert reopened.status_code == 200 and reopened.json()["due_at"] is None
    print("other edits still go through; clearing the deadline reopens it")

    # ---------------------------------------------------------- clean up --
    print("\n--- removal ---")
    removed = client.delete(
        f"/api/v1/classrooms/{classroom['id']}/members/{student['id']}", headers=teacher["auth"]
    )
    assert removed.status_code == 204, removed.text
    assert client.get("/api/v1/assignments", headers=student["auth"]).json()["assignments"] == []
    print("removing a student takes their homework away with them")

    assert client.delete(f"/api/v1/classrooms/{classroom['id']}", headers=teacher["auth"]).status_code == 204
    assert client.get(f"/api/v1/classrooms/{classroom['id']}", headers=teacher["auth"]).status_code == 404
    left = {item["id"]: item for item in client.get(
        "/api/v1/assignments", headers=teacher["auth"]
    ).json()["assignments"]}
    assert assignment["id"] not in left, "homework set for that class alone went with it"
    assert left[shared["id"]]["classroom_ids"] == [second["id"]], left[shared["id"]]
    print("deleting the class removed it and its homework; shared homework stays with the other class")


# ------------------------------------------------------- the shared library --
# This section is the only one that writes globally visible state, so it runs
# last, in a client of its own, under a try/finally that always tidies up.
# The tokens from above are just strings and outlive their client.
try:
    with TestClient(app) as client:
        print("\n--- library imports ---")
        signed_in = client.post(
            "/api/v1/auth/login", json={"username": ADMIN, "password": "password123"}
        )
        assert signed_in.status_code == 200, signed_in.text
        assert signed_in.json()["user"]["role"] == "admin"
        admin = {"Authorization": f"Bearer {signed_in.json()['access_token']}"}
        document = client.get(f"/api/v1/decks/{DECK}/export").json()[:3]

        # The shared library comes from KanjiBase now (library_sync_test.py
        # covers it), so there is no JSON way into it — for an admin either. The
        # flag is refused outright rather than quietly downgraded to a personal
        # import, so a mistaken request is obvious.
        for actor in (student, teacher, {"role": "admin", "auth": admin}):
            denied = client.post(
                "/api/v1/decks/import",
                json={"slug": LIBRARY_SLUG, "as_library": True, "entries": document},
                headers=actor["auth"],
            )
            print(f"{actor['role']} importing into the library -> {denied.status_code}")
            assert denied.status_code == 403, denied.text
        public = {d["id"] for d in client.get("/api/v1/decks").json()["decks"]}
        assert LIBRARY_SLUG not in public, "a refused import must not have written anything"

        # Without the flag an admin's import is personal, exactly like anyone else's.
        personal = client.post(
            "/api/v1/decks/import",
            json={"slug": LIBRARY_SLUG, "entries": document},
            headers=admin,
        )
        assert personal.status_code == 201, personal.text
        mine = personal.json()["deck"]
        assert mine["id"] != LIBRARY_SLUG and mine["is_custom"] is True
        print(f"an admin import without the flag stayed personal ({mine['id'][:8]}…)")
        assert client.delete(f"/api/v1/decks/{mine['id']}", headers=admin).status_code == 204

        # A library deck is still not deletable through the API, admin or not.
        assert client.delete(f"/api/v1/decks/{LIBRARY_SLUG}", headers=admin).status_code == 404
        print("DELETE /decks/{id} still refuses library decks")
finally:
    database(_clean_up)
    print("removed the test's library deck and admin account")

print("\nOK")
