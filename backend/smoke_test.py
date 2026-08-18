"""Ad-hoc smoke test: parsing, grading rules, and a full pass over the API."""

from __future__ import annotations

import sys

from fastapi.testclient import TestClient

from app.api.deps import get_quiz_service
from app.main import app
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services.kana import diff_readings, normalise_reading

# ---------------------------------------------------------------- furigana --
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

# ------------------------------------------------------- reading comparison --
print("\n--- reading comparison (distance 0 = 1pt, 1 = half pt, else 0) ---")
DIFF_CASES = [
    ("いちねんせい", "いちねんせい", 0),      # exact
    ("イチネンセイ", "いちねんせい", 0),      # katakana folds to hiragana
    (" いちねんせい ", "いちねんせい", 0),    # whitespace ignored
    ("いちねんせえ", "いちねんせい", 1),      # one substitution
    ("いちねんせ", "いちねんせい", 1),        # one missing kana
    ("いちねんせいい", "いちねんせい", 1),    # one extra kana
    ("いちねん", "いちねんせい", 2),          # too far off
    ("がっこう", "がっこう", 0),
    ("がつこう", "がっこう", 1),              # small tsu missed
]
for typed, expected, want in DIFF_CASES:
    distance, cells = diff_readings(normalise_reading(typed), expected)
    marks = "".join("○" if cell.status == "match" else "✗" for cell in cells)
    print(f"{typed:<14} vs {expected:<10} distance={distance:<2} {marks}")
    assert distance == want, (typed, expected, distance, want)

# ------------------------------------------------------------ grading rules --
print("\n--- grading through the quiz service ---")
quiz_service = get_quiz_service()
session = quiz_service.create_session(
    "Elementary_1-80", mode="tango_to_reading", question_count=6, seed=42
)
outcomes = []
for position, question in enumerate(session.questions):
    truth = question.expected_text or ""
    if position % 3 == 0:  # perfect
        typed = truth
    elif position % 3 == 1:  # one character off
        typed = truth[:-1] + ("あ" if truth[-1] != "あ" else "い")
    else:  # nonsense
        typed = "ぬぬぬぬぬ"
    graded, _, _ = quiz_service.answer(session.id, question.id, text=typed)
    outcomes.append((question.prompt.surface, truth, typed, graded.score))
    print(f"{question.prompt.surface:<8} expected={truth:<12} typed={typed:<12} score={graded.score}")

assert [score for *_, score in outcomes] == [1.0, 0.5, 0.0, 1.0, 0.5, 0.0], outcomes
assert session.score == 3.0, session.score
assert session.correct_count == 2, session.correct_count
print(f"session score = {session.score} / {len(session.questions)}")

# ------------------------------------------------------------------- api ----
print("\n--- api ---")
client = TestClient(app)

assert client.get("/").status_code == 200

decks = client.get("/api/v1/decks").json()["decks"]
print("decks:", decks)
deck_id = decks[0]["id"]

modes = client.get("/api/v1/quiz/modes").json()["modes"]
print("modes:", [(m["key"], m["answer_type"]) for m in modes])
assert {m["key"] for m in modes} == {"tango_to_imi", "tango_to_reading"}

login = client.post("/api/v1/auth/login", json={"username": "demo", "password": "demo1234"})
assert login.status_code == 200, login.text
auth = {"Authorization": f"Bearer {login.json()['access_token']}"}

# -- multiple choice still works -------------------------------------------
created = client.post(
    "/api/v1/quiz/sessions",
    json={"deck_id": deck_id, "mode": "tango_to_imi", "question_count": 3, "choice_count": 4},
    headers=auth,
)
assert created.status_code == 201, created.text
choice_session = created.json()
assert choice_session["answer_type"] == "choice"
first = choice_session["questions"][0]
assert len(first["options"]) == 4
assert len({o["text"] for o in first["options"]}) == 4, "duplicate option texts"

choice_answer = client.post(
    f"/api/v1/quiz/sessions/{choice_session['id']}/answers",
    json={"question_id": first["id"], "option_id": first["options"][0]["id"]},
).json()
print("choice answer:", {k: choice_answer[k] for k in ("score", "is_correct", "bamboo_awarded")})
assert choice_answer["score"] in (0.0, 1.0)

# -- typed reading over the wire -------------------------------------------
created = client.post(
    "/api/v1/quiz/sessions",
    json={"deck_id": deck_id, "mode": "tango_to_reading", "question_count": 3},
    headers=auth,
)
assert created.status_code == 201, created.text
reading_session = created.json()
assert reading_session["answer_type"] == "text"

question = reading_session["questions"][0]
assert question["options"] == [], "typed questions must not ship options"
assert question["prompt"]["reading"] == "", "the reading must not leak to the client"
assert all(seg["ruby"] is None for seg in question["prompt"]["segments"]), "furigana must be hidden"
print("reading prompt:", question["prompt"]["surface"])

before = client.get("/api/v1/garden", headers=auth).json()["bamboo"]
typed_answer = client.post(
    f"/api/v1/quiz/sessions/{reading_session['id']}/answers",
    json={"question_id": question["id"], "text": "まちがい"},
).json()
after = client.get("/api/v1/garden", headers=auth).json()["bamboo"]
print(
    f"typed 'まちがい' for {question['prompt']['surface']} -> expected "
    f"'{typed_answer['expected_text']}', score {typed_answer['score']}, "
    f"bamboo {before} -> {after}"
)
assert typed_answer["answer_type"] == "text"
assert typed_answer["diff"], "a diff must be returned so the client can highlight mistakes"
assert after - before == int(typed_answer["score"] * 10)
assert typed_answer["bamboo_balance"] == after

empty = client.post(
    f"/api/v1/quiz/sessions/{reading_session['id']}/answers",
    json={"question_id": reading_session["questions"][1]["id"], "text": "   "},
)
assert empty.status_code == 422, empty.status_code

# -- garden -----------------------------------------------------------------
assert client.get("/api/v1/garden").status_code == 401, "garden must require auth"

garden = client.get("/api/v1/garden", headers=auth).json()
assert garden["size"] == 8
shop = client.get("/api/v1/garden/shop", headers=auth).json()["plants"]
print("shop:", [(p["id"], p["cost"]) for p in shop])
assert len(shop) > 5

balance = garden["bamboo"]
cheapest = min(shop, key=lambda p: p["cost"])
planted = client.post(
    "/api/v1/garden/tiles", json={"x": 2, "y": 3, "plant_id": cheapest["id"]}, headers=auth
).json()
print(f"planted {cheapest['id']} at (2,3): bamboo {balance} -> {planted['bamboo']}")
assert planted["bamboo"] == balance - cheapest["cost"]
assert any(t["x"] == 2 and t["y"] == 3 for t in planted["tiles"])

assert (
    client.post(
        "/api/v1/garden/tiles", json={"x": 2, "y": 3, "plant_id": cheapest["id"]}, headers=auth
    ).status_code
    == 400
), "planting the same thing twice must fail"
assert (
    client.post(
        "/api/v1/garden/tiles", json={"x": 8, "y": 0, "plant_id": cheapest["id"]}, headers=auth
    ).status_code
    == 400
), "out-of-bounds must fail"
assert (
    client.post(
        "/api/v1/garden/tiles", json={"x": 0, "y": 0, "plant_id": "nope"}, headers=auth
    ).status_code
    == 400
), "unknown plant must fail"

# Replacing refunds the old plant, so the net cost is the difference.
second_cheapest = sorted(shop, key=lambda p: p["cost"])[1]
replaced = client.post(
    "/api/v1/garden/tiles", json={"x": 2, "y": 3, "plant_id": second_cheapest["id"]}, headers=auth
).json()
expected_balance = planted["bamboo"] + cheapest["cost"] // 2 - second_cheapest["cost"]
print(f"replaced with {second_cheapest['id']}: bamboo {planted['bamboo']} -> {replaced['bamboo']}")
assert replaced["bamboo"] == expected_balance, (replaced["bamboo"], expected_balance)
assert len(replaced["tiles"]) == 1

cleared = client.delete("/api/v1/garden/tiles/2/3", headers=auth).json()
print(f"cleared (2,3): bamboo {replaced['bamboo']} -> {cleared['bamboo']}")
assert cleared["bamboo"] == replaced["bamboo"] + second_cheapest["cost"] // 2
assert cleared["tiles"] == []
assert client.delete("/api/v1/garden/tiles/2/3", headers=auth).status_code == 400

# -- guests earn nothing ----------------------------------------------------
guest_session = client.post(
    "/api/v1/quiz/sessions",
    json={"deck_id": deck_id, "mode": "tango_to_imi", "question_count": 1},
).json()
guest_question = guest_session["questions"][0]
guest_answer = client.post(
    f"/api/v1/quiz/sessions/{guest_session['id']}/answers",
    json={"question_id": guest_question["id"], "option_id": guest_question["options"][0]["id"]},
).json()
assert guest_answer["bamboo_awarded"] == 0
assert guest_answer["bamboo_balance"] is None

assert client.post("/api/v1/auth/login", json={"username": "demo", "password": "x"}).status_code == 401

print("\nOK")
sys.exit(0)
