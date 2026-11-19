"""Verify a running deployment through the nginx proxy.

    python live_check.py [base_url]        # default http://localhost:3000
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
import uuid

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
            # 204 No Content has an empty body.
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


status, health = call("GET", "/health")
print(f"health: {health}")
assert status == 200 and health["database"] == "ok"

# The seeded demo account must work — that is what the login screen advertises.
status, demo = call("POST", "/auth/login", {"username": "demo", "password": "demo1234"})
assert status == 200, demo
assert len(demo["access_token"].split(".")) == 3, "expected a JWT"
print(f"demo login ok ({demo['user']['role']}), token has 3 JWT parts")

# Everything below runs as a throwaway account. The garden assertions depend on
# the starting bamboo balance, and reusing `demo` made them fail once its
# balance had been spent down by earlier runs.
username = f"livecheck_{uuid.uuid4().hex[:8]}"
status, registered = call(
    "POST", "/auth/register", {"username": username, "password": "password123"}
)
assert status == 201, registered
token = registered["access_token"]
print(f"running as a fresh account: {username}")

status, deck = call("GET", f"/decks/{DECK}")
assert status == 200, deck
print(f"deck: {deck['kanji_count']} kanji, {deck['vocab_count']} words")

# ----------------------------------------------------------- reading quiz ---
status, session = call(
    "POST", "/quiz/sessions", {"deck_id": DECK, "mode": "tango_to_reading", "question_count": 6}, token
)
assert status == 201, session
print(f"\nreading session {session['id']}")
question = session["questions"][0]
print(f"  prompt {question['prompt']['surface']!r}, reading sent {question['prompt']['reading']!r}")
assert question["prompt"]["reading"] == "" and question["options"] == []

_, wallet_before = call("GET", "/garden", token=token)
print("\n  answer                 typed            score  bamboo")
total = 0.0
#: The balance as each answer leaves it: a mistake costs only what the session
#: has earned so far, so the wallet never ends below where it started.
expected_balance = wallet_before["bamboo"]
session_total = 0
for index, item in enumerate(session["questions"]):
    _, probe = call(
        "POST",
        f"/quiz/sessions/{session['id']}/answers",
        {"question_id": item["id"], "text": "ぬ"},
        token,
    )
    truth = probe["expected_text"]
    total += probe["score"]
    session_total += probe["bamboo_awarded"]
    expected_balance = wallet_before["bamboo"] + max(0, session_total)
    assert probe["bamboo_balance"] == expected_balance, probe
    print(
        f"  {item['prompt']['surface']:<8} {truth:<12} {probe['submitted_text']:<12} "
        f"{probe['score']:<6} {probe['bamboo_awarded']:+d}"
    )
progress = probe["progress"]
_, wallet_after = call("GET", "/garden", token=token)
print(f"\n  progress: {progress}")
print(f"  bamboo {wallet_before['bamboo']} -> {wallet_after['bamboo']}")
assert progress["finished"] is True
# Answered "ぬ" throughout: mostly mistakes, which cost only what the session earned.
assert wallet_after["bamboo"] == expected_balance

# ---------------------------------------------------------------- garden ----
status, shop = call("GET", "/garden/shop", token=token)
cheapest = min(shop["plants"], key=lambda p: p["cost"])
print(f"\nshop: {len(shop['plants'])} plants, cheapest {cheapest['name']} @ {cheapest['cost']}")

_, before = call("GET", "/garden", token=token)
print(f"garden: {before['ground']} ground, care {before['care']['stage']}")

status, planted = call(
    "POST", "/garden/items", {"plant_id": cheapest["id"], "x": 0.3, "y": 0.7}, token
)
assert status == 201, planted
item = planted["items"][-1]
print(f"placed at (0.3, 0.7): {before['bamboo']} -> {planted['bamboo']}")
assert planted["bamboo"] == before["bamboo"] - cheapest["cost"]

# Moving and resizing cost nothing — only owning things does.
status, moved = call(
    "PATCH", f"/garden/items/{item['id']}", {"x": 0.6, "scale": 1.5, "bring_to_front": True}, token
)
assert status == 200, moved
front = next(i for i in moved["items"] if i["id"] == item["id"])
assert moved["bamboo"] == planted["bamboo"] and front["x"] == 0.6 and front["scale"] == 1.5
print(f"moved and resized for free (scale {front['scale']})")

status, ground = call("PUT", "/garden/ground", {"ground": "moss"}, token)
assert status == 200 and ground["ground"] == "moss", ground
print("ground switched to moss")

status, cleared = call("DELETE", f"/garden/items/{item['id']}", token=token)
assert status == 200, cleared
print(f"removed: {moved['bamboo']} -> {cleared['bamboo']}")
assert cleared["bamboo"] == moved["bamboo"] + cheapest["cost"] // 2

status, _ = call("GET", "/garden")
print(f"unauthenticated /garden -> {status}")
assert status == 401

# ----------------------------------------------------------- custom decks ---
first = deck["entries"][0]
picked = [item["id"] for item in deck["entries"][1]["vocab"][:2]]
status, made = call(
    "POST",
    "/decks/custom",
    {"title": "live check deck", "source_deck_id": DECK, "kanji": [first["kanji"]], "vocab_ids": picked},
    token,
)
assert status == 201, made
custom = made["deck"]
print(
    f"\nbuilt {custom['id']}: whole 「{first['kanji']}」 + {len(picked)} picked "
    f"= {custom['vocab_count']} words"
)
assert custom["vocab_count"] == len(first["vocab"]) + len(picked)

status, listing = call("GET", "/decks", token=token)
assert custom["id"] in {d["id"] for d in listing["decks"]}
status, public = call("GET", "/decks")
assert custom["id"] not in {d["id"] for d in public["decks"]}, "custom decks must stay private"

status, detail = call("GET", f"/decks/{custom['id']}", token=token)
allowed = {i["surface"] for e in detail["entries"] for i in e["vocab"]}
status, quiz = call(
    "POST", "/quiz/sessions", {"deck_id": custom["id"], "question_count": 4}, token
)
assert status == 201, quiz
drawn = {q["prompt"]["surface"] for q in quiz["questions"]}
print(f"quiz on the custom deck drew {drawn}")
assert drawn <= allowed

status, _ = call("POST", "/quiz/sessions", {"deck_id": custom["id"]})
print(f"guest practising someone's custom deck -> {status}")
assert status == 400

status, _ = call("DELETE", f"/decks/{custom['id']}", token=token)
assert status == 204
assert call("GET", f"/decks/{custom['id']}", token=token)[0] == 404
print("deleted cleanly")

# ------------------------------------------------------------ import/export --
status, document = call("GET", f"/decks/{DECK}/export")
assert status == 200 and isinstance(document, list)
print(f"\nexported {len(document)} entries")

# The library as it stands — JSON decks, KanjiBase courses, or both — must be
# exactly the same after someone imports a deck of their own.
_, before_import = call("GET", "/decks")
library_before = {d["id"] for d in before_import["decks"] if d["kind"] == "library"}

status, imported = call(
    "POST", "/decks/import", {"slug": "live-check", "title": "Live check", "entries": document[:4]}, token
)
assert status == 201, imported
print(f"imported: {imported['imported_kanji']} kanji, {imported['imported_vocab']} words")
_, after_import = call("GET", "/decks")
library_after = {d["id"] for d in after_import["decks"] if d["kind"] == "library"}
assert library_after == library_before, "the library must stay untouched"
status, _ = call("DELETE", f"/decks/{imported['deck']['id']}", token=token)
assert status == 204
print("import stayed personal and was removed again")

# Publishing to the shared library is admin-only, and the proxy must pass the
# flag through rather than dropping it (which would silently make it personal).
status, refused = call(
    "POST",
    "/decks/import",
    {"slug": "live-check-library", "as_library": True, "entries": document[:2]},
    token,
)
print(f"ordinary account publishing to the library -> {status}: {refused['detail']}")
assert status == 403, refused
_, library = call("GET", "/decks")
assert "live-check-library" not in {d["id"] for d in library["decks"]}

# ---------------------------------------------------------------- reader ----
sample = "山田先生は大学で日本文学を教えます。一年生の学生は先月から花見に行きました。"
status, analysis = call("POST", "/analyze", {"text": sample})
assert status == 200, analysis
print(f"\nreader input: {sample}")
print(
    f"  {analysis['total_kanji']} kanji ({analysis['distinct_kanji']} distinct, "
    f"{analysis['unknown_kanji']} unknown), {analysis['matched_words']} words matched"
)
rendered = "".join(
    tok["surface"] if tok["kind"] == "text" else f"{tok['surface']}[{tok['reading'] or '?'}]"
    for tok in analysis["tokens"]
)
print(f"  {rendered}")
assert "".join(t["surface"] for t in analysis["tokens"]) == sample, "annotation must be lossless"
assert analysis["matched_words"] > 0

print("\nOK")
