"""End-to-end check of offline sync: `POST /sync` and the deck ETag.

    KANTANJI_DATABASE_URL=postgresql+asyncpg://... python sync_test.py

Everything runs against throwaway accounts, so the demo users are untouched.
"""

from __future__ import annotations

# First: sets up the scratch KanjiBase and switches off the background sync
# before anything reads the settings.
from testlib import library_deck  # isort: skip

import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

#: The sample course's library deck, synced from KanjiBase (see testlib.py).
DECK = library_deck()
settings = get_settings()
PER_POINT = settings.bamboo_per_point


def suffix() -> str:
    return uuid.uuid4().hex[:8]


def now() -> datetime:
    return datetime.now(timezone.utc)


def op(kind: str, **fields) -> dict:
    return {"op_id": str(uuid.uuid4()), "kind": kind, "created_at": now().isoformat(), **fields}


with TestClient(app) as client:

    def register(role: str = "student") -> dict:
        name = f"sync_{role}_{suffix()}"
        response = client.post(
            "/api/v1/auth/register",
            json={"username": name, "password": "password123", "role": role},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        return {"name": name, "auth": {"Authorization": f"Bearer {body['access_token']}"}}

    def sync(user: dict, operations: list[dict]) -> dict:
        response = client.post("/api/v1/sync", json={"operations": operations}, headers=user["auth"])
        assert response.status_code == 200, response.text
        return response.json()

    def balance(user: dict) -> int:
        return client.get("/api/v1/garden", headers=user["auth"]).json()["bamboo"]

    student = register()

    # ---------------------------------------------------------------- etag --
    print("--- deck etag ---")
    first = client.get(f"/api/v1/decks/{DECK}", headers=student["auth"])
    assert first.status_code == 200
    etag = first.headers.get("etag")
    assert etag and etag.startswith('W/"'), etag
    again = client.get(
        f"/api/v1/decks/{DECK}", headers={**student["auth"], "If-None-Match": etag}
    )
    assert again.status_code == 304 and again.content == b"", again.status_code
    assert again.headers.get("etag") == etag
    stale = client.get(
        f"/api/v1/decks/{DECK}", headers={**student["auth"], "If-None-Match": 'W/"nope"'}
    )
    assert stale.status_code == 200
    print(f"unchanged deck answers 304 ({len(first.content):,} bytes saved)")

    deck = first.json()
    vocab = [item for entry in deck["entries"] for item in entry["vocab"] if item["imi"] and item["surface"]]
    meanings = {item["id"]: item["imi"] for item in vocab}

    shop = client.get("/api/v1/garden/shop", headers=student["auth"]).json()
    assert shop["rules"]["bamboo_per_point"] == PER_POINT, shop.get("rules")
    print(f"shop hands the client its rules: {shop['rules']}")

    # ---------------------------------------------------- practice: meaning --
    print("\n--- practice, word -> meaning ---")
    words = vocab[:5]
    wrong = next(item["imi"] for item in vocab if item["imi"].lower() != words[3]["imi"].lower())
    answers = [{"vocab_id": item["id"], "chosen_meaning": item["imi"]} for item in words[:3]]
    # Case and spacing do not matter: the generator treats those as the same option.
    answers[2]["chosen_meaning"] = "  " + words[2]["imi"].upper() + " "
    answers.append({"vocab_id": words[3]["id"], "chosen_meaning": wrong})
    answers.append({"vocab_id": words[4]["id"]})  # left unanswered

    start = balance(student)
    practice = op(
        "practice.finished",
        deck_id=DECK,
        mode="tango_to_imi",
        completed_at=(now() - timedelta(minutes=3)).isoformat(),
        answers=answers,
        # A device has no say in its score. Extra fields are ignored.
        score=999,
        bamboo_awarded=999,
    )
    result = sync(student, [practice])["results"][0]
    print(f"graded {result['score']}/{result['max_score']}, paid {result['bamboo_awarded']}")
    assert result["status"] == "applied", result
    assert (result["score"], result["max_score"]) == (3.0, 5.0), result
    assert result["bamboo_awarded"] == 3 * PER_POINT
    assert balance(student) == start + 3 * PER_POINT

    # The whole point of receipts: a retry is answered, not re-applied.
    replay = sync(student, [practice])["results"][0]
    assert replay["replayed"] is True and replay["status"] == "applied", replay
    assert replay["bamboo_awarded"] == 3 * PER_POINT
    assert balance(student) == start + 3 * PER_POINT, "a replay must not pay twice"
    print("replaying the same operation is answered from its receipt; no second payout")

    # ---------------------------------------------------- practice: reading --
    print("\n--- practice, word -> reading ---")
    readable = [
        item
        for item in vocab
        if any("一" <= ch <= "鿿" for ch in item["surface"])
        and all("ぁ" <= ch <= "ゟ" or ch == "ー" for ch in item["reading"])
        and len(item["reading"]) >= 3
    ][:5]
    exact, typo, wrong_word, empty, katakana = readable
    to_katakana = "".join(chr(ord(ch) + 0x60) if "ぁ" <= ch <= "ゖ" else ch for ch in katakana["reading"])
    answers = [
        {"vocab_id": exact["id"], "text": exact["reading"]},
        {"vocab_id": typo["id"], "text": typo["reading"][:-1]},  # one kana short
        {"vocab_id": wrong_word["id"], "text": "ぬ" * 6},
        {"vocab_id": empty["id"], "text": ""},
        {"vocab_id": katakana["id"], "text": to_katakana},  # katakana is normalised
    ]
    before = balance(student)
    result = sync(
        student,
        [
            op(
                "practice.finished",
                deck_id=DECK,
                mode="tango_to_reading",
                completed_at=(now() - timedelta(minutes=1)).isoformat(),
                answers=answers,
            )
        ],
    )["results"][0]
    print(f"graded {result['score']}/{result['max_score']}, paid {result['bamboo_awarded']}")
    assert result["status"] == "applied", result
    assert result["score"] == 2.5, result
    # Floored per answer, like live practice: 10 + 5 + 0 + 0 + 10.
    assert result["bamboo_awarded"] == PER_POINT + PER_POINT // 2 + PER_POINT
    assert balance(student) == before + result["bamboo_awarded"]

    # ----------------------------------------------- practice: meaning -> word --
    print("\n--- practice, meaning -> word ---")
    with_kanji = [item for item in vocab if any("一" <= ch <= "鿿" for ch in item["surface"])]
    right, padded, also_right, mistaken, blank = with_kanji[60:65]
    other = next(item for item in with_kanji if item["surface"] != mistaken["surface"])
    answers = [
        {"vocab_id": right["id"], "chosen_word": right["surface"]},
        {"vocab_id": padded["id"], "chosen_word": f" {padded['surface']} "},
        {"vocab_id": also_right["id"], "chosen_word": also_right["surface"]},
        # A look-alike was picked: graded by the word, so it scores nothing.
        {"vocab_id": mistaken["id"], "chosen_word": other["surface"]},
        {"vocab_id": blank["id"]},  # left unanswered
    ]
    before = balance(student)
    result = sync(
        student,
        [
            op(
                "practice.finished",
                deck_id=DECK,
                mode="imi_to_tango",
                completed_at=(now() - timedelta(seconds=30)).isoformat(),
                answers=answers,
            )
        ],
    )["results"][0]
    print(f"graded {result['score']}/{result['max_score']}, paid {result['bamboo_awarded']}")
    assert result["status"] == "applied", result
    assert (result["score"], result["max_score"]) == (3.0, 5.0), result
    assert result["bamboo_awarded"] == 3 * PER_POINT
    assert balance(student) == before + 3 * PER_POINT

    # Sending a meaning where a word was asked for earns nothing.
    result = sync(
        student,
        [
            op(
                "practice.finished",
                deck_id=DECK,
                mode="imi_to_tango",
                completed_at=now().isoformat(),
                answers=[{"vocab_id": right["id"], "chosen_meaning": right["imi"]}],
            )
        ],
    )["results"][0]
    assert result["status"] == "applied" and result["score"] == 0.0, result
    print("a meaning sent for meaning -> word scores 0")

    # ------------------------------------------------------------ rejected --
    print("\n--- rejections ---")
    good = op(
        "practice.finished",
        deck_id=DECK,
        mode="tango_to_imi",
        completed_at=now().isoformat(),
        answers=[{"vocab_id": vocab[10]["id"], "chosen_meaning": vocab[10]["imi"]}],
    )
    cases = [
        (
            op("practice.finished", deck_id=DECK, mode="tango_to_imi", completed_at=now().isoformat(),
               answers=[{"vocab_id": str(uuid.uuid4()), "chosen_meaning": "x"}]),
            "a word that is not in the deck",
        ),
        (
            op("practice.finished", deck_id=DECK, mode="tango_to_imi", completed_at=now().isoformat(),
               answers=[{"vocab_id": vocab[0]["id"]}, {"vocab_id": vocab[0]["id"]}]),
            "the same word twice",
        ),
        (
            op("practice.finished", deck_id=DECK, mode="tango_to_imi",
               completed_at=(now() + timedelta(hours=2)).isoformat(),
               answers=[{"vocab_id": vocab[0]["id"]}]),
            "dated in the future",
        ),
        (
            op("practice.finished", deck_id=DECK, mode="tango_to_imi",
               completed_at=(now() - timedelta(days=31)).isoformat(),
               answers=[{"vocab_id": vocab[0]["id"]}]),
            "more than 30 days old",
        ),
        (
            op("practice.finished", deck_id=DECK, mode="test", completed_at=now().isoformat(),
               answers=[{"vocab_id": vocab[0]["id"]}]),
            "a mode that cannot be played offline",
        ),
        (
            op("practice.finished", deck_id=str(uuid.uuid4()), mode="tango_to_imi",
               completed_at=now().isoformat(), answers=[{"vocab_id": vocab[0]["id"]}]),
            "a deck that is not visible",
        ),
        ({"op_id": str(uuid.uuid4()), "kind": "garden.teleport"}, "an operation nobody knows"),
        ({"not": "an operation"}, "something unreadable"),
    ]
    before = balance(student)
    body = sync(student, [operation for operation, _ in cases] + [good])
    for (_, why), outcome in zip(cases, body["results"]):
        assert outcome["status"] == "rejected", (why, outcome)
        assert outcome["reason"], why
        # Reasons are shown to the learner, so they must not quote ids.
        assert not any(len(part) >= 32 and all(c in "0123456789abcdef-" for c in part)
                       for part in outcome["reason"].split()), outcome["reason"]
        print(f"rejected ({why}): {outcome['reason']}")
    assert body["results"][-1]["status"] == "applied", "rejections must not block the rest"
    assert balance(student) == before + PER_POINT
    print("the good operation after them still applied")

    # A rejection is final, and a retry is rejected the same way.
    retried = sync(student, [cases[0][0]])["results"][0]
    assert retried["status"] == "rejected" and retried["replayed"] is True

    # ------------------------------------------------------- garden replay --
    print("\n--- garden ---")
    gardener = register()
    plants = sorted(shop["plants"], key=lambda plant: plant["cost"])
    cheap = plants[0]
    lantern_id = str(uuid.uuid4())
    body = sync(
        gardener,
        [op("garden.place", client_item_id=lantern_id, plant_id=cheap["id"], x=0.3, y=0.6, scale=1.2)],
    )
    assert body["results"][0]["status"] == "applied", body["results"]
    placed = [item for item in body["garden"]["items"] if item["client_id"] == lantern_id]
    assert len(placed) == 1, body["garden"]["items"]
    print(f"placed {cheap['id']} offline; the server knows it by its client id")

    # A later sync names it the only way the device could when it queued the move.
    body = sync(
        gardener,
        [op("garden.update", item={"client_id": lantern_id}, x=0.8, y=0.2, bring_to_front=True)],
    )
    assert body["results"][0]["status"] == "applied", body["results"]
    moved = next(item for item in body["garden"]["items"] if item["client_id"] == lantern_id)
    assert (moved["x"], moved["y"]) == (0.8, 0.2), moved
    print("moved it in a later request, by client id")

    # Practice synced in the same batch pays first, so offline earnings can be
    # spent offline. Then spend more than the wallet holds: the overspend is
    # rejected and the rest stands.
    earned = op(
        "practice.finished",
        deck_id=DECK,
        mode="tango_to_imi",
        completed_at=now().isoformat(),
        answers=[{"vocab_id": item["id"], "chosen_meaning": item["imi"]} for item in vocab[40:50]],
    )
    body = sync(gardener, [earned])
    wallet = body["garden"]["bamboo"]
    dearest = plants[-1]
    affordable = wallet // dearest["cost"]
    assert affordable >= 1, (wallet, dearest)
    spree = [
        op("garden.place", client_item_id=str(uuid.uuid4()), plant_id=dearest["id"], x=0.5, y=0.5)
        for _ in range(affordable + 1)
    ]
    body = sync(gardener, spree + [op("garden.ground", ground="moss")])
    statuses = [outcome["status"] for outcome in body["results"]]
    assert statuses == ["applied"] * affordable + ["rejected", "applied"], statuses
    assert body["garden"]["ground"] == "moss"
    assert body["garden"]["bamboo"] == wallet - affordable * dearest["cost"]
    print(f"bought {affordable} x {dearest['id']}, the next was refused "
          f"({body['results'][affordable]['reason']}), the ground still changed")

    body = sync(
        gardener,
        [
            op("garden.remove", item={"client_id": lantern_id}),
            op("garden.remove", item={"client_id": lantern_id}),
            op("garden.update", item={"id": 2_000_000_000}, x=0.1),
        ],
    )
    assert [o["status"] for o in body["results"]] == ["applied", "rejected", "rejected"]
    print("removing it twice, or moving an item that is not there, is refused harmlessly")

    # --------------------------------------------- care only moves forwards --
    print("\n--- care clock ---")
    care_before = client.get("/api/v1/garden", headers=student["auth"]).json()["care"]
    late_arrival = op(
        "practice.finished",
        deck_id=DECK,
        mode="tango_to_imi",
        completed_at=(now() - timedelta(days=2)).isoformat(),
        answers=[{"vocab_id": vocab[20]["id"], "chosen_meaning": vocab[20]["imi"]}],
    )
    before = balance(student)
    assert sync(student, [late_arrival])["results"][0]["status"] == "applied"
    care_after = client.get("/api/v1/garden", headers=student["auth"]).json()["care"]
    assert care_after["last_practised_at"] == care_before["last_practised_at"], (care_before, care_after)
    assert balance(student) == before + PER_POINT, "an out-of-order session still earns"
    print("an older session synced late earns bamboo but does not move the care clock back")

    # ------------------------------------------------------------ homework --
    print("\n--- homework done offline ---")
    teacher = register("teacher")
    pupil = register()
    classroom = client.post("/api/v1/classrooms", json={"name": "Offline 101"}, headers=teacher["auth"]).json()
    joined = client.post(
        "/api/v1/classrooms/join", json={"join_code": classroom["join_code"]}, headers=pupil["auth"]
    )
    assert joined.status_code == 200, joined.text

    made = client.post(
        f"/api/v1/classrooms/{classroom['id']}/assignments",
        json={
            "title": "Train drill",
            "kind": "deck_practice",
            "deck_id": DECK,
            "mode": "tango_to_imi",
            "question_count": 5,
            "min_pass_rate": 0.6,
            "due_at": (now() + timedelta(days=1)).isoformat(),
        },
        headers=teacher["auth"],
    )
    assert made.status_code == 201, made.text
    homework = made.json()
    # The public id, so the device finds its offline copy under the same key.
    assert homework["deck_id"] == DECK, homework["deck_id"]
    created_at = datetime.fromisoformat(homework["created_at"])

    def homework_op(count: int, completed: datetime, mode: str = "tango_to_imi") -> dict:
        return op(
            "practice.finished",
            deck_id=DECK,
            mode=mode,
            assignment_id=homework["id"],
            completed_at=completed.isoformat(),
            answers=[{"vocab_id": item["id"], "chosen_meaning": item["imi"]} for item in vocab[30 : 30 + count]],
        )

    on_time = sync(pupil, [homework_op(5, now())])["results"][0]
    assert on_time["status"] == "applied", on_time
    assert on_time["submission"]["offline"] is True and on_time["submission"]["late"] is False
    assert on_time["submission"]["passed"] is True
    print(f"filed: {on_time['score']}/{on_time['max_score']}, offline={on_time['submission']['offline']}")

    for operation, why in [
        (homework_op(3, now()), "only part of the paper"),
        (homework_op(5, now(), mode="tango_to_reading"), "a different exercise than was set"),
        (homework_op(5, created_at - timedelta(hours=1)), "dated before it was set"),
    ]:
        outcome = sync(pupil, [operation])["results"][0]
        assert outcome["status"] == "rejected", (why, outcome)
        print(f"rejected ({why}): {outcome['reason']}")

    # An outsider cannot file against someone else's class.
    outsider = sync(register(), [homework_op(5, now())])["results"][0]
    assert outsider["status"] == "rejected"

    # Lateness is judged by when the work was done. Move the deadline into the
    # past, then hand in one attempt finished before it and one after.
    deadline = now() + timedelta(seconds=2)
    assert client.patch(
        f"/api/v1/assignments/{homework['id']}",
        json={"due_at": deadline.isoformat()},
        headers=teacher["auth"],
    ).status_code == 200
    time.sleep(3)
    before_deadline = sync(pupil, [homework_op(5, deadline - timedelta(seconds=1))])["results"][0]
    after_deadline = sync(pupil, [homework_op(5, now())])["results"][0]
    assert before_deadline["submission"]["late"] is False, before_deadline
    assert after_deadline["submission"]["late"] is True, after_deadline
    print("synced after the deadline but done before it: on time; done after it: late")

    sheet = client.get("/api/v1/assignments", headers=teacher["auth"]).json()["assignments"]
    row = next(item for item in sheet if item["id"] == homework["id"])["submissions"][0]
    assert row["offline"] is True and row["attempts"] == 3, row
    print(f"the teacher sees {row['attempts']} attempts, marked as done offline")

    # Test homework carries a secret answer key, so it never runs offline.
    test = client.post(
        "/api/v1/tests",
        json={
            "title": "Secret paper",
            "classroom_ids": [classroom["id"]],
            "questions": [{"answer_type": "text", "prompt": "学生", "expected_text": "がくせい"}],
        },
        headers=teacher["auth"],
    ).json()
    test_hw = client.post(
        f"/api/v1/classrooms/{classroom['id']}/assignments",
        json={"title": "Paper", "kind": "test", "test_id": test["id"]},
        headers=teacher["auth"],
    ).json()
    refused = sync(
        pupil,
        [
            op(
                "practice.finished",
                deck_id=DECK,
                mode="tango_to_imi",
                assignment_id=test_hw["id"],
                completed_at=now().isoformat(),
                answers=[{"vocab_id": vocab[0]["id"], "chosen_meaning": vocab[0]["imi"]}],
            )
        ],
    )["results"][0]
    assert refused["status"] == "rejected", refused
    print(f"test homework refused offline: {refused['reason']}")

    # ------------------------------------------------------------ guarding --
    assert client.post("/api/v1/sync", json={"operations": []}).status_code == 401
    too_many = client.post(
        "/api/v1/sync", json={"operations": [{}] * 201}, headers=student["auth"]
    )
    assert too_many.status_code == 422
    print("\nsync needs a signed-in user and caps a batch at 200 operations")

print("\nsync test: PASS")
