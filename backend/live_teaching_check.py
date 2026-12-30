"""Verify roles, classrooms, tests and homework against a running deployment.

    python live_teaching_check.py [base_url]     # default http://localhost:3000
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000").rstrip("/")
API = f"{BASE}/api/v1"


def call(method: str, path: str, body: object | None = None, token: str | None = None):
    request = urllib.request.Request(
        f"{API}{path}",
        method=method,
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        headers={
            "Content-Type": "application/json",
            **({"Authorization": f"Bearer {token}"} if token else {}),
        },
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "null")


# The library comes from KanjiBase, so its deck ids are not known in advance:
# use the first course (a library deck with lessons) the server offers.
_, _catalog = call("GET", "/decks")
DECK = next(
    (d["id"] for d in _catalog["decks"] if d["kind"] == "library" and d.get("lesson_count")),
    None,
)
assert DECK, "no KanjiBase course in the library: load one (backend/dev_seed_kanjibase.py) and sync"
print(f"library deck under test: {DECK}")


def register(role: str) -> dict:
    name = f"{role}_{uuid.uuid4().hex[:8]}"
    status, body = call(
        "POST", "/auth/register", {"username": name, "password": "password123", "role": role}
    )
    assert status == 201, body
    return {"name": name, "id": body["user"]["id"], "role": body["user"]["role"], "token": body["access_token"]}


teacher = register("teacher")
student = register("student")
print(f"registered {teacher['name']} ({teacher['role']}) and {student['name']} ({student['role']})")

status, _ = call("POST", "/auth/register", {"username": "x" + uuid.uuid4().hex[:6], "password": "password123", "role": "admin"})
print(f"self-registering as admin -> {status}")
assert status == 422

# -- the seeded demo accounts are what the UI hints at -----------------------
for username, password, expected in (
    ("demo", "demo1234", "student"),
    ("teacher", "teacher1234", "teacher"),
):
    status, body = call("POST", "/auth/login", {"username": username, "password": password})
    assert status == 200, body
    print(f"demo login {username!r} -> role {body['user']['role']}")
    assert body["user"]["role"] == expected

# -- classroom ---------------------------------------------------------------
status, classroom = call(
    "POST", "/classrooms", {"name": "Live check class", "description": ""}, teacher["token"]
)
assert status == 201, classroom
code = classroom["join_code"]
print(f"\ncreated class with join code {code}")

status, joined = call("POST", "/classrooms/join", {"join_code": code}, student["token"])
assert status == 200, joined
assert joined["join_code"] is None
print("student joined; the code is hidden from them")

status, denied = call("POST", "/classrooms", {"name": "Nope"}, student["token"])
print(f"student creating a class -> {denied.get('detail') if status == 403 else status}")
assert status == 403

# -- deck sharing ------------------------------------------------------------
status, deck = call("GET", f"/decks/{DECK}")
kanji = [deck["entries"][0]["kanji"], deck["entries"][1]["kanji"]]
status, made = call(
    "POST",
    "/decks/custom",
    {"title": "Week 1", "source_deck_id": DECK, "kanji": kanji, "vocab_ids": []},
    teacher["token"],
)
assert status == 201, made
deck_id = made["deck"]["id"]

assert call("GET", f"/decks/{deck_id}", token=student["token"])[0] == 404
status, _ = call("PUT", f"/classrooms/{classroom['id']}/decks/{deck_id}", None, teacher["token"])
assert status == 204
assert call("GET", f"/decks/{deck_id}", token=student["token"])[0] == 200
print("deck shared with the class is visible to the student")
assert call("PATCH", f"/decks/custom/{deck_id}", {"title": "Mine"}, student["token"])[0] == 400
print("...but read-only for them")

# -- test --------------------------------------------------------------------
status, test = call(
    "POST",
    "/tests",
    {
        "title": "Live check test",
        "description": "",
        "results_shown": "after_submit",
        "classroom_ids": [classroom["id"]],
        "questions": [
            {
                "answer_type": "choice",
                "prompt": "一年生",
                "points": 2,
                "options": [
                    {"text": "first-year student", "is_correct": True},
                    {"text": "one day"},
                ],
            },
            {"answer_type": "text", "prompt": "学生", "expected_text": "がくせい", "points": 1},
        ],
    },
    teacher["token"],
)
assert status == 201, test
print(f"\nwrote a test: {test['question_count']} questions worth {test['total_points']}")

status, student_view = call("GET", f"/tests/{test['id']}", token=student["token"])
assert status == 200
assert all(q["expected_text"] is None for q in student_view["questions"])
assert all(o["is_correct"] is None for q in student_view["questions"] for o in q["options"])
print("the student's copy has the answer key stripped")

# The student can find it on their Tests tab and sit it.
status, available = call("GET", "/tests/available", token=student["token"])
assert status == 200, available
mine = {item["id"]: item for item in available}
assert test["id"] in mine, "a test set for my class shows up"
assert mine[test["id"]]["is_open"] is True
print(f"student sees {len(available)} available test(s), open now")

status, sitting = call("POST", f"/tests/{test['id']}/attempts", token=student["token"])
assert status == 201, sitting
# A test is handed in as a whole paper, not graded one answer at a time.
status, graded = call(
    "POST",
    f"/quiz/sessions/{sitting['id']}/submit",
    {
        "answers": [
            (
                {"question_id": q["id"], "option_id": q["options"][0]["id"]}
                if q["answer_type"] == "choice"
                else {"question_id": q["id"], "text": "がくせい"}
            )
            for q in sitting["questions"]
        ]
    },
    student["token"],
)
assert status == 200, graded
assert graded["progress"]["finished"] is True
assert any(r["correct_option_id"] for r in graded["results"]), "the key comes back only now"

status, after = call("GET", "/tests/available", token=student["token"])
recorded = {item["id"]: item for item in after}[test["id"]]
print(f"sat it: {recorded['attempts']} attempt, best {recorded['best_score']}/{recorded['total_points']}")
assert recorded["attempts"] == 1

# Lock it behind a future time and the student can see it but not start it.
later = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
call("PATCH", f"/tests/{test['id']}", {"available_from": later}, teacher["token"])
status, blocked = call("POST", f"/tests/{test['id']}/attempts", token=student["token"])
print(f"before it opens -> {status}: {blocked['detail']}")
assert status == 400
call("PATCH", f"/tests/{test['id']}", {"available_from": None, "clear_available_from": True}, teacher["token"])

# -- homework ----------------------------------------------------------------
due = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
status, homework = call(
    "POST",
    f"/classrooms/{classroom['id']}/assignments",
    {"title": "Week 1 test", "kind": "test", "test_id": test["id"], "due_at": due, "min_pass_rate": 0.6},
    teacher["token"],
)
assert status == 201, homework
print(f"set homework due {homework['due_at']} at {homework['min_pass_rate']:.0%} to pass")

status, mine = call("GET", "/assignments", token=student["token"])
assert len(mine["assignments"]) == 1
assert mine["assignments"][0]["submissions"] is None, "students must not see the class results"

# -- sit it ------------------------------------------------------------------
status, attempt = call("POST", f"/assignments/{homework['id']}/attempts", None, student["token"])
assert status == 201, attempt
print(f"\nattempt has {len(attempt['questions'])} questions worth {attempt['progress']['max_score']}")
assert attempt["assignment_id"] == homework["id"]

answers = []
for question in attempt["questions"]:
    if question["answer_type"] == "choice":
        key = next(q for q in test["questions"] if q["id"] == question["id"])
        correct = next(o["id"] for o in key["options"] if o["is_correct"])
        answers.append({"question_id": question["id"], "option_id": correct})
    else:
        answers.append({"question_id": question["id"], "text": "がくせい"})
status, result = call(
    "POST", f"/quiz/sessions/{attempt['id']}/submit", {"answers": answers}, student["token"]
)
assert status == 200, result

print(f"final: {result['progress']['score']} / {result['progress']['max_score']}")
submission = result["submission"]
print(f"filed: passed={submission['passed']}, late={submission['late']}")
assert submission["passed"] is True and submission["late"] is False

status, teacher_view = call("GET", f"/assignments/{homework['id']}", token=teacher["token"])
print(f"teacher sees {teacher_view['passed_count']}/{teacher_view['class_size']} passed")
assert teacher_view["passed_count"] == 1

# -- clean up ----------------------------------------------------------------
assert call("DELETE", f"/classrooms/{classroom['id']}", None, teacher["token"])[0] == 204
assert call("DELETE", f"/decks/{deck_id}", None, teacher["token"])[0] == 204
print("\nOK")
