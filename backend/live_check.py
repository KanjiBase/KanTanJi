"""Verify a running deployment through the nginx proxy.

    python live_check.py [base_url]        # default http://localhost:3000

The quiz endpoints never reveal the answer, so to grade a *correct* answer this
script looks the reading up in /decks — something only a test harness would do.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000").rstrip("/")
API = f"{BASE}/api/v1"
DECK = "Elementary_1-80"
BAMBOO_PER_POINT = 10


def call(method: str, path: str, body: dict | None = None, token: str | None = None):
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
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "{}")


def mutate(reading: str) -> str:
    """Change exactly one character, for the half-point case."""
    replacement = "ぬ" if reading[-1] != "ぬ" else "め"
    return reading[:-1] + replacement


status, login = call("POST", "/auth/login", {"username": "demo", "password": "demo1234"})
assert status == 200, login
token = login["access_token"]
print(f"signed in as {login['user']['display_name']}")

# Answer key, for grading purposes only.
status, deck = call("GET", f"/decks/{DECK}")
assert status == 200, deck
readings = {
    item["id"]: item["reading"] for entry in deck["entries"] for item in entry["vocab"]
}
print(f"deck: {deck['kanji_count']} kanji, {deck['vocab_count']} words")

# --------------------------------------------------------------- reading ---
status, session = call(
    "POST",
    "/quiz/sessions",
    {"deck_id": DECK, "mode": "tango_to_reading", "question_count": 6},
    token,
)
assert status == 201, session
assert session["answer_type"] == "text"

leak = session["questions"][0]["prompt"]
print(f"\nreading session {session['id']}")
print(f"  prompt {leak['surface']!r}, reading sent {leak['reading']!r}, options {session['questions'][0]['options']}")
assert leak["reading"] == "" and session["questions"][0]["options"] == []
assert all(seg["ruby"] is None for seg in leak["segments"]), "furigana must be hidden"

_, wallet_before = call("GET", "/garden", token=token)
expected_score = 0.0

print("\n  answer                 typed            score  bamboo")
for position, question in enumerate(session["questions"]):
    truth = readings[question["prompt"]["vocab_id"]]
    if position % 3 == 0:
        typed, want = truth, 1.0                    # exactly right
    elif position % 3 == 1:
        typed, want = mutate(truth), 0.5            # one character off
    else:
        typed, want = "ぬぬぬぬぬぬ", 0.0            # nonsense
    status, graded = call(
        "POST", f"/quiz/sessions/{session['id']}/answers",
        {"question_id": question["id"], "text": typed}, token,
    )
    assert status == 200, graded
    assert graded["score"] == want, (question["prompt"]["surface"], truth, typed, graded["score"])
    assert graded["bamboo_awarded"] == int(want * BAMBOO_PER_POINT)
    expected_score += want
    print(
        f"  {question['prompt']['surface']:<8} {truth:<12} {typed:<14} "
        f"{graded['score']:<6} +{graded['bamboo_awarded']}"
    )

progress = graded["progress"]
print(f"\n  progress: {progress}")
assert progress["finished"] and progress["score"] == expected_score
assert progress["correct"] == 2, progress

_, wallet_after = call("GET", "/garden", token=token)
earned = wallet_after["bamboo"] - wallet_before["bamboo"]
print(f"  bamboo {wallet_before['bamboo']} -> {wallet_after['bamboo']} (+{earned} for {expected_score} points)")
assert earned == int(expected_score * BAMBOO_PER_POINT)

# ---------------------------------------------------------------- choice ---
status, choice_session = call(
    "POST",
    "/quiz/sessions",
    {"deck_id": DECK, "mode": "tango_to_imi", "question_count": 2, "choice_count": 4},
    token,
)
assert status == 201 and choice_session["answer_type"] == "choice"
cq = choice_session["questions"][0]
assert len(cq["options"]) == 4 and len({o["text"] for o in cq["options"]}) == 4
_, choice_answer = call(
    "POST", f"/quiz/sessions/{choice_session['id']}/answers",
    {"question_id": cq["id"], "option_id": cq["options"][0]["id"]}, token,
)
print(f"\nchoice question: score {choice_answer['score']}, bamboo +{choice_answer['bamboo_awarded']}")
assert choice_answer["score"] in (0.0, 1.0)

# ---------------------------------------------------------------- garden ---
status, shop = call("GET", "/garden/shop", token=token)
assert status == 200
cheapest = min(shop["plants"], key=lambda p: p["cost"])
print(f"\nshop: {len(shop['plants'])} plants, cheapest {cheapest['name']} @ {cheapest['cost']}")

_, before = call("GET", "/garden", token=token)
status, planted = call("POST", "/garden/tiles", {"x": 3, "y": 4, "plant_id": cheapest["id"]}, token)
assert status == 200, planted
print(f"planted at (3,4): {before['bamboo']} -> {planted['bamboo']}")
assert planted["bamboo"] == before["bamboo"] - cheapest["cost"]
assert planted["tiles"][0]["x"] == 3 and planted["tiles"][0]["y"] == 4

status, oob = call("POST", "/garden/tiles", {"x": 8, "y": 0, "plant_id": cheapest["id"]}, token)
print(f"out-of-bounds tile -> {status}: {oob.get('detail')}")
assert status == 400

status, cleared = call("DELETE", "/garden/tiles/3/4", token=token)
assert status == 200, cleared
print(f"dug up: {planted['bamboo']} -> {cleared['bamboo']} (half of {cheapest['cost']} refunded)")
assert cleared["bamboo"] == planted["bamboo"] + cheapest["cost"] // 2
assert cleared["tiles"] == []

status, _ = call("GET", "/garden")
print(f"unauthenticated /garden -> {status}")
assert status == 401

print("\nOK")
