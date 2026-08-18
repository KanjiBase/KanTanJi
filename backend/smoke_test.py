"""Ad-hoc smoke test: parser sanity + a full pass over the public API."""

from __future__ import annotations

import sys

from fastapi.testclient import TestClient

from app.main import app
from app.services.furigana import parse_tango, reading_of, surface_of

CASES = [
    "一<いち>年<ねん>生<せい>",
    "＜一日＞＜ついたち＞",
    "お＜土産＞＜みやげ＞",
    "ローマ法＜ほう＞王＜おう＞",
    "(お)正＜しょう＞月＜がつ＞",
    "チェコ人＜じん＞",
    "玉＜たま＞ねぎ",
    "一＜ひと＞人＜り＞っ子＜こ＞",
    "日＜に＞本＜ほん＞、日＜にっ＞本＜ぽん＞",
    "～足＜そく＞",
    "田＜た＞んぼ",
]

print("--- furigana parser ---")
for raw in CASES:
    segments = parse_tango(raw)
    rendered = " ".join(f"{s.text}[{s.ruby}]" if s.ruby else s.text for s in segments)
    print(f"{raw:<28} surface={surface_of(segments):<10} reading={reading_of(segments):<14} {rendered}")

print("\n--- api ---")
client = TestClient(app)

assert client.get("/").status_code == 200

decks = client.get("/api/v1/decks").json()["decks"]
print("decks:", decks)
assert decks, "no decks loaded"
deck_id = decks[0]["id"]

modes = client.get("/api/v1/quiz/modes").json()
print("modes:", modes)

login = client.post("/api/v1/auth/login", json={"username": "demo", "password": "demo1234"})
print("login:", login.status_code)
assert login.status_code == 200, login.text
token = login.json()["access_token"]

me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
assert me.status_code == 200, me.text
print("me:", me.json())

created = client.post(
    "/api/v1/quiz/sessions",
    json={"deck_id": deck_id, "question_count": 5, "choice_count": 4},
    headers={"Authorization": f"Bearer {token}"},
)
assert created.status_code == 201, created.text
session = created.json()
print(f"session {session['id']} with {len(session['questions'])} questions")

first = session["questions"][0]
print("prompt:", first["prompt"]["surface"], f"({first['prompt']['reading']})")
for option in first["options"]:
    print("   -", option["text"])
assert len(first["options"]) == 4, first["options"]
assert len({o["text"] for o in first["options"]}) == 4, "duplicate option texts"

for question in session["questions"]:
    answer = client.post(
        f"/api/v1/quiz/sessions/{session['id']}/answers",
        json={"question_id": question["id"], "option_id": question["options"][0]["id"]},
    )
    assert answer.status_code == 200, answer.text
progress = answer.json()["progress"]
print("final progress:", progress)
assert progress["finished"] is True

replay = client.post(
    f"/api/v1/quiz/sessions/{session['id']}/answers",
    json={"question_id": session["questions"][0]["id"], "option_id": "x"},
)
assert replay.status_code == 400, replay.text

bad_login = client.post("/api/v1/auth/login", json={"username": "demo", "password": "nope"})
assert bad_login.status_code == 401, bad_login.text

print("\nOK")
sys.exit(0)
