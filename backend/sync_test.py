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
from sqlalchemy import select, update

from app.core.config import get_settings
from app.db import models
from app.db.session import session_scope
from app.main import app
from app.services import chest_catalogue

#: The sample course's library deck, synced from KanjiBase (see testlib.py).
DECK = library_deck()
settings = get_settings()
PER_POINT = settings.bamboo_per_point
# A fixed catalogue of chests, so tuning data/chests.json cannot break this
# suite (cards_test.py checks the real file): the streak chest drops one item
# and one card, and a card chest is given for each practice from half the points.
chest_catalogue._cache[settings.chests_path] = chest_catalogue.parse_chests(
    {
        "chests": [
            {"id": "streak", "name": {"en": "Streak chest"}, "earned": True, "drops": {"items": 1, "cards": 1}},
            {"id": "cards", "name": {"en": "Card chest"}, "cost": 40, "drops": {"cards": 2},
             "for_practice": {"min_ratio": 0.5}},
        ]
    }
)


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

    def fund(user: dict, bamboo: int) -> None:
        """Set a balance straight in the table: a new account's buys nothing in the shop."""

        async def write() -> None:
            async with session_scope() as session:
                user_id = select(models.User.id).where(models.User.username == user["name"]).scalar_subquery()
                await session.execute(update(models.Garden).where(models.Garden.user_id == user_id).values(bamboo=bamboo))

        balance(user)  # the garden row exists once it has been looked at
        client.portal.call(write)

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
    # Right, right, right at ×1.5, then two mistakes in a row: 10 + 10 + 15 - 5 - 10.
    assert result["bamboo_awarded"] == 20, result
    assert balance(student) == start + 20

    # The whole point of receipts: a retry is answered, not re-applied.
    replay = sync(student, [practice])["results"][0]
    assert replay["replayed"] is True and replay["status"] == "applied", replay
    assert replay["bamboo_awarded"] == 20
    assert balance(student) == start + 20, "a replay must not pay twice"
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
    # The last kana in katakana: the other script is a mistake, one kana off.
    last = katakana["reading"][-1]
    one_in_katakana = katakana["reading"][:-1] + (chr(ord(last) + 0x60) if "ぁ" <= last <= "ゖ" else last)
    answers = [
        {"vocab_id": exact["id"], "text": exact["reading"]},
        {"vocab_id": typo["id"], "text": typo["reading"][:-1]},  # one kana short
        {"vocab_id": wrong_word["id"], "text": "ぬ" * 6},
        {"vocab_id": empty["id"], "text": ""},
        {"vocab_id": katakana["id"], "text": one_in_katakana},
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
    assert result["score"] == 2.0, result
    # Right, one short (half a point), two mistakes in a row, one kana in the
    # other script (half): 10 + 5 - 5 - 10 + 5.
    assert result["bamboo_awarded"] == 5, result
    assert balance(student) == before + result["bamboo_awarded"]

    # A word written the same as another (十分: じゅっぷん, じゅうぶん): only the
    # word is shown, so each entry is right read the other way too.
    by_surface: dict[str, list[dict]] = {}
    for item in vocab:
        by_surface.setdefault(item["surface"], []).append(item)
    pair = next(
        items
        for items in by_surface.values()
        if len({item["reading"] for item in items}) == 2
        and all(item["reading"] and all("ぁ" <= ch <= "ゖ" for ch in item["reading"]) for item in items)
        and any("一" <= ch <= "鿿" for ch in items[0]["surface"])
    )
    first_word = pair[0]
    second_word = next(item for item in pair if item["reading"] != first_word["reading"])
    result = sync(
        student,
        [
            op(
                "practice.finished",
                deck_id=DECK,
                mode="tango_to_reading",
                completed_at=(now() - timedelta(seconds=50)).isoformat(),
                answers=[
                    {"vocab_id": first_word["id"], "text": second_word["reading"]},
                    {"vocab_id": second_word["id"], "text": first_word["reading"]},
                ],
            )
        ],
    )["results"][0]
    assert result["status"] == "applied", result
    assert (result["score"], result["max_score"]) == (2.0, 2.0), result
    print(
        f"{first_word['surface']} read {second_word['reading']} and {first_word['reading']}, "
        f"each asked as the other: {result['score']}/{result['max_score']}"
    )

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
    assert result["bamboo_awarded"] == 20, result
    assert balance(student) == before + 20

    # ------------------------------------------- the combo and the penalties --
    print("\n--- the combo and the penalties ---")
    rules = shop["rules"]
    assert [(tier["at"], tier["multiplier"]) for tier in rules["combo_tiers"]] == [(3, 1.5), (6, 2.0), (10, 3.0)], rules
    assert (rules["miss_penalty"], rules["miss_penalty_step"], rules["miss_penalty_max"]) == (5, 5, 15), rules
    flawless = vocab[30:40]
    before = balance(student)
    result = sync(
        student,
        [
            op(
                "practice.finished",
                deck_id=DECK,
                mode="tango_to_imi",
                completed_at=now().isoformat(),
                answers=[{"vocab_id": item["id"], "chosen_meaning": item["imi"]} for item in flawless],
            )
        ],
    )["results"][0]
    # Ten in a row, through every tier: 10 10 15 15 15 20 20 20 20 30.
    assert result["status"] == "applied" and result["bamboo_awarded"] == 175, result
    assert balance(student) == before + 175
    print(f"ten right in a row pay {result['bamboo_awarded']} (not {10 * PER_POINT})")

    # Mistakes cost more for several in a row, but only out of what the session
    # earned: a bad session pays 0 and takes nothing from the wallet.
    def right_answer(item):
        return {"vocab_id": item["id"], "chosen_meaning": item["imi"]}

    def wrong_answer(item):
        return {
            "vocab_id": item["id"],
            "chosen_meaning": next(v["imi"] for v in vocab if v["imi"].lower() != item["imi"].lower()),
        }

    def practice(answers):
        return op(
            "practice.finished",
            deck_id=DECK,
            mode="tango_to_imi",
            completed_at=now().isoformat(),
            answers=answers,
        )

    learner = register()
    starting = balance(learner)
    costly = practice([wrong_answer(item) for item in vocab[40:46]])
    result = sync(learner, [costly])["results"][0]
    # -5 -10 -15 -15 -15 -15 comes to 0, not -75.
    assert result["status"] == "applied" and result["bamboo_awarded"] == 0, result
    assert balance(learner) == starting, (starting, balance(learner))
    again = sync(learner, [costly])["results"][0]
    assert again["replayed"] is True and balance(learner) == starting, "a replay changes nothing"
    # One right, then three wrong: 10 -5 -10 -15. The mistakes take back the
    # 10 the session earned, and no more.
    result = sync(learner, [practice([right_answer(vocab[46])] + [wrong_answer(item) for item in vocab[47:50]])])
    assert result["results"][0]["bamboo_awarded"] == 0 and balance(learner) == starting, result
    # Later right answers pay back earlier mistakes: -5 -10 +10 +10 +15 = 20.
    result = sync(
        learner,
        [practice([wrong_answer(vocab[50]), wrong_answer(vocab[51])] + [right_answer(item) for item in vocab[52:55]])],
    )
    assert result["results"][0]["bamboo_awarded"] == 20 and balance(learner) == starting + 20, result
    print("a bad session pays 0, never less (six wrong: 0, not -75); later right answers pay back earlier mistakes (20)")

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

    # ------------------------------------- practice: meaning -> word, written --
    print("\n--- practice, meaning -> word, written ---")
    by_reading, by_kanji, one_short, as_meaning, unanswered = readable
    answers = [
        {"vocab_id": by_reading["id"], "text": by_reading["reading"]},
        # Typed with an IME: the kanji are just as right.
        {"vocab_id": by_kanji["id"], "text": by_kanji["surface"]},
        {"vocab_id": one_short["id"], "text": one_short["reading"][:-1]},
        {"vocab_id": as_meaning["id"], "text": as_meaning["imi"]},
        {"vocab_id": unanswered["id"], "text": ""},
    ]
    result = sync(
        student,
        [
            op(
                "practice.finished",
                deck_id=DECK,
                mode="imi_to_reading",
                completed_at=now().isoformat(),
                answers=answers,
            )
        ],
    )["results"][0]
    print(f"graded {result['score']}/{result['max_score']}")
    assert result["status"] == "applied", result
    assert (result["score"], result["max_score"]) == (2.5, 5.0), result

    # The same answers with kanji asked for: only the one typed with its kanji
    # counts. The reading earns nothing, and neither does the reading one kana
    # short, which would otherwise be half.
    result = sync(
        student,
        [
            op(
                "practice.finished",
                deck_id=DECK,
                mode="imi_to_reading",
                completed_at=now().isoformat(),
                require_kanji=True,
                answers=answers,
            )
        ],
    )["results"][0]
    assert result["status"] == "applied", result
    assert (result["score"], result["max_score"]) == (1.0, 5.0), result
    print("kanji asked for: only the answer typed with its kanji counts (1/5)")

    # Words with no kanji, in a deck of one's own: a synonym is right, and a
    # katakana word must be typed in katakana.
    kana_deck = client.post(
        "/api/v1/decks/import",
        json={
            "slug": "sync-kana",
            "title": "Kana words",
            "entries": [
                {"kanji": "一", "vocab": [{"tango": "一<いち>", "imi": "jedna"}]},
                {
                    "kanji": "",
                    "vocab": [
                        {"tango": "ちょっと", "imi": "trochu, chvilku"},
                        {"tango": "すこし", "imi": "trochu"},
                        {"tango": "テレビ", "imi": "televize"},
                    ],
                },
            ],
        },
        headers=student["auth"],
    ).json()["deck"]
    kana_items = {
        item["surface"]: item
        for entry in client.get(f"/api/v1/decks/{kana_deck['id']}", headers=student["auth"]).json()["entries"]
        if entry["kana"]
        for item in entry["vocab"]
    }
    result = sync(
        student,
        [
            op(
                "practice.finished",
                deck_id=kana_deck["id"],
                mode="imi_to_reading",
                completed_at=now().isoformat(),
                answers=[
                    {"vocab_id": kana_items["ちょっと"]["id"], "text": "すこし"},
                    {"vocab_id": kana_items["テレビ"]["id"], "text": "てれび"},
                    {"vocab_id": kana_items["すこし"]["id"], "text": "すこ"},
                ],
            )
        ],
    )["results"][0]
    assert result["status"] == "applied" and (result["score"], result["max_score"]) == (1.5, 3.0), result
    print("kana words: a synonym is right; a katakana word in hiragana is wrong; one kana short is half")
    # Asking for kanji changes nothing for words written without them.
    result = sync(
        student,
        [
            op(
                "practice.finished",
                deck_id=kana_deck["id"],
                mode="imi_to_reading",
                completed_at=now().isoformat(),
                require_kanji=True,
                answers=[
                    {"vocab_id": kana_items["ちょっと"]["id"], "text": "すこし"},
                    {"vocab_id": kana_items["テレビ"]["id"], "text": "てれび"},
                    {"vocab_id": kana_items["すこし"]["id"], "text": "すこ"},
                ],
            )
        ],
    )["results"][0]
    assert result["status"] == "applied" and (result["score"], result["max_score"]) == (1.5, 3.0), result
    print("kana words with kanji asked for: graded the same")
    for mode, answer in [
        ("imi_to_tango", {"chosen_word": "ちょっと"}),
        ("tango_to_imi", {"chosen_meaning": "trochu, chvilku"}),
    ]:
        result = sync(
            student,
            [
                op(
                    "practice.finished",
                    deck_id=kana_deck["id"],
                    mode=mode,
                    completed_at=now().isoformat(),
                    answers=[{"vocab_id": kana_items["ちょっと"]["id"], **answer}],
                )
            ],
        )["results"][0]
        assert result["status"] == "applied" and result["score"] == 1.0, (mode, result)
    # Word -> reading never asks a kana word, so a session claiming one is refused.
    result = sync(
        student,
        [
            op(
                "practice.finished",
                deck_id=kana_deck["id"],
                mode="tango_to_reading",
                completed_at=now().isoformat(),
                answers=[{"vocab_id": kana_items["ちょっと"]["id"], "text": "ちょっと"}],
            )
        ],
    )["results"][0]
    assert result["status"] == "rejected", result
    print("kana words are graded in both choice exercises; word -> reading refuses them")
    assert client.delete(f"/api/v1/decks/{kana_deck['id']}", headers=student["auth"]).status_code == 204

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
    cheap, dearest = plants[0], plants[-1]
    fund(gardener, cheap["cost"] + dearest["cost"])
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
            "results_shown": "after_submit",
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

    # ------------------------------------------------------- streak chests --
    print("\n--- streak chests ---")
    streaker = register()
    pick = [item for item in vocab if item["imi"]][:5]

    def practice_on(completed_at: datetime, right: int, total: int = 5, offset: int = 0) -> dict:
        """A word -> meaning practice with ``right`` of ``total`` answered correctly."""
        answers = [
            {"vocab_id": item["id"], "chosen_meaning": item["imi"]} if n < right else {"vocab_id": item["id"]}
            for n, item in enumerate(pick[:total])
        ]
        return op(
            "practice.finished",
            deck_id=DECK,
            mode="tango_to_imi",
            completed_at=completed_at.isoformat(),
            utc_offset_minutes=offset,
            answers=answers,
        )

    def garden_of(user: dict) -> dict:
        return client.get("/api/v1/garden", headers=user["auth"]).json()

    base = now() - timedelta(minutes=10)
    day_of = lambda days_ago: (base - timedelta(days=days_ago)).date()  # noqa: E731

    # Six perfect days with a hole three days back: no chest yet.
    for days_ago in (7, 6, 5, 3, 2, 1):
        result = sync(streaker, [practice_on(base - timedelta(days=days_ago), right=5)])["results"][0]
        assert result["status"] == "applied", result
        assert result["streak"]["day"] == day_of(days_ago).isoformat(), result["streak"]
        assert result["streak"]["became_complete"] and result["streak"]["chests_awarded"] == 0
    assert garden_of(streaker)["chests"] == 0
    print("six perfect days around a missing one: no chest")

    hole = base - timedelta(days=4)
    short = sync(streaker, [practice_on(hole, right=4, total=4)])["results"][0]
    assert short["status"] == "applied" and short["streak"] is None, short
    print("a 4-question practice pays bamboo but does not count towards the streak")
    for n in (1, 2):
        result = sync(streaker, [practice_on(hole, right=3)])["results"][0]
        assert result["streak"]["day_complete"] is False, (n, result["streak"])
    nearly = sync(streaker, [practice_on(hole, right=2)])["results"][0]
    assert nearly["streak"]["day_complete"] is False, "40% does not qualify"
    third = practice_on(hole, right=3)
    result = sync(streaker, [third])["results"][0]
    assert result["streak"]["became_complete"] is True, result["streak"]
    assert result["streak"]["chests_awarded"] == 1, "filling the hole joins seven days"
    garden = garden_of(streaker)
    assert garden["chests"] == 1, garden["chests"]
    print("the third half-right practice, synced late, completes the missing day: 1 chest")

    again = sync(streaker, [third])["results"][0]
    assert again["replayed"] and again["streak"]["chests_awarded"] == 1
    extra = sync(streaker, [practice_on(hole, right=5)])["results"][0]
    assert extra["streak"]["day_complete"] and not extra["streak"]["became_complete"]
    assert extra["streak"]["chests_awarded"] == 0
    assert garden_of(streaker)["chests"] == 1, "neither a replay nor a later practice pays twice"

    days = garden_of(streaker)["streak_days"]
    assert [d["day"] for d in days] == sorted(d["day"] for d in days), "oldest first"
    assert {d["day"] for d in days} >= {day_of(n).isoformat() for n in range(1, 8)}
    hole_day = next(d for d in days if d["day"] == day_of(4).isoformat())
    assert (hole_day["perfect"], hole_day["qualifying"]) == (1, 4), hole_day

    # The learner's own day: 20:00 UTC yesterday is 06:00 today at UTC+10.
    yesterday = (now() - timedelta(days=1)).replace(hour=20, minute=0, second=0, microsecond=0)
    local = sync(streaker, [practice_on(yesterday, right=3, offset=600)])["results"][0]
    assert local["streak"]["day"] == (yesterday + timedelta(hours=10)).date().isoformat(), local
    assert local["streak"]["day"] != yesterday.date().isoformat()
    print(f"20:00 UTC at UTC+10 counts for {local['streak']['day']}, the learner's own day")

    # ------------------------------------------------------ practice chests --
    print("\n--- practice chests ---")
    giver = register()
    shop_rules = client.get("/api/v1/garden/shop", headers=giver["auth"]).json()["rules"]
    assert shop_rules["practice_chest"] == {"id": "cards", "name": {"en": "Card chest"}, "min_ratio": 0.5, "drops": {"cards": 2}}, shop_rules
    half = practice_on(base, right=3)
    given = sync(giver, [half])["results"][0]
    assert given["status"] == "applied" and given["chest_awarded"] == "cards", given
    assert garden_of(giver)["owned_chests"] == {"cards": 1}
    print("a practice with 3 of 5 right gives a card chest, waiting to be opened")
    replay = sync(giver, [half])["results"][0]
    assert replay["replayed"] and replay["chest_awarded"] == "cards", replay
    assert garden_of(giver)["owned_chests"] == {"cards": 1}, "a replay gives nothing twice"
    poor = sync(giver, [practice_on(base, right=2)])["results"][0]
    assert poor["status"] == "applied" and poor["chest_awarded"] is None, "40% gives no chest"
    too_short = sync(giver, [practice_on(base, right=4, total=4)])["results"][0]
    assert too_short["status"] == "applied" and too_short["chest_awarded"] is None, "4 questions give no chest"
    late = sync(giver, [practice_on(base - timedelta(days=5), right=5), practice_on(base, right=5)])["results"]
    assert [result["chest_awarded"] for result in late] == ["cards", "cards"], late
    assert garden_of(giver)["owned_chests"] == {"cards": 3}
    print("40% or 4 questions give none; two synced together, one of them days late, give two")
    opened = client.post("/api/v1/garden/chests/cards/open?owned=true", headers=giver["auth"])
    assert opened.status_code == 200, opened.text
    assert len(opened.json()["cards"]) == 2 and opened.json()["garden"]["owned_chests"] == {"cards": 2}
    assert opened.json()["garden"]["bamboo"] == garden_of(giver)["bamboo"]
    print("opening one takes it from the ones given, not from the bamboo")

    rules = client.get("/api/v1/garden/shop", headers=streaker["auth"]).json()["rules"]
    assert rules["streak_days"] == settings.streak_days
    assert abs(sum(rules["drop_rates"].values()) - 1) < 1e-9, rules["drop_rates"]

    # Opening it: one item onto the shelf, rolled on the server.
    before = garden_of(streaker)
    opened = client.post("/api/v1/garden/chests/open", headers=streaker["auth"])
    assert opened.status_code == 200, opened.text
    opened = opened.json()
    won = opened["plant"]
    assert opened["rarity"] == won["rarity"] in {"common", "rare", "epic", "legendary"}
    assert opened["garden"]["chests"] == 0
    assert opened["garden"]["inventory"] == {won["id"]: 1}, opened["garden"]["inventory"]
    assert opened["garden"]["bamboo"] == before["bamboo"]
    assert [drop["card"]["kind"] for drop in opened["cards"]] == ["kanji"], opened["cards"]
    print(f"opened the chest: {won['name']} ({won['rarity']}) and the card "
          f"{opened['cards'][0]['card']['face']} ({opened['cards'][0]['rarity']})")
    empty = client.post("/api/v1/garden/chests/open", headers=streaker["auth"])
    assert empty.status_code == 400, empty.text
    print(f"no chest left: {empty.json()['detail']}")

    # Placing from the shelf is free; taking it out puts it back on the shelf.
    placed = client.post(
        "/api/v1/garden/items",
        json={"plant_id": won["id"], "x": 0.5, "y": 0.5, "from_inventory": True},
        headers=streaker["auth"],
    ).json()
    item = placed["items"][-1]
    assert item["plant_id"] == won["id"] and item["from_inventory"] is True
    assert placed["bamboo"] == before["bamboo"] and placed["inventory"] == {}
    again = client.post(
        "/api/v1/garden/items",
        json={"plant_id": won["id"], "x": 0.4, "y": 0.4, "from_inventory": True},
        headers=streaker["auth"],
    )
    assert again.status_code == 400, "only as many as are owned"
    back = client.delete(f"/api/v1/garden/items/{item['id']}", headers=streaker["auth"]).json()
    assert back["inventory"] == {won["id"]: 1} and back["bamboo"] == before["bamboo"]
    print("placed for free, and removing it put it back on the shelf with no refund")

    # The same offline: placed through the queue, then the scene cleared.
    client_id = str(uuid.uuid4())
    done = sync(
        streaker,
        [
            op("garden.place", client_item_id=client_id, plant_id=won["id"], x=0.3, y=0.7, from_inventory=True),
            op("garden.clear"),
        ],
    )
    assert [r["status"] for r in done["results"]] == ["applied", "applied"], done["results"]
    assert done["garden"]["inventory"] == {won["id"]: 1} and done["garden"]["items"] == []
    assert done["garden"]["bamboo"] == before["bamboo"]
    refused = sync(
        streaker,
        [op("garden.place", client_item_id=str(uuid.uuid4()), plant_id="torii" if won["id"] != "torii" else "deer", x=0.5, y=0.5, from_inventory=True)],
    )["results"][0]
    assert refused["status"] == "rejected", refused
    print(f"offline too; an item not owned is refused: {refused['reason']}")

    # ---------------------------------------------------------------- tags --
    print("\n--- practice limited to tags ---")
    tagger = register("teacher")
    tagged = client.post(
        "/api/v1/decks/import",
        json={
            "slug": "tagged-sync",
            "title": "Tagged",
            "entries": [{
                "kanji": "一",
                "vocab": [
                    {"tango": "一<いち>", "imi": "jedna", "labels": ["meishi"]},
                    {"tango": "一<ひと>つ", "imi": "jeden kus", "labels": ["counter", "meishi"]},
                    {"tango": "一<いち>日<にち>", "imi": "jeden den"},
                ],
            }],
        },
        headers=tagger["auth"],
    ).json()["deck"]["id"]
    tag_words = {v["surface"]: v for e in client.get(f"/api/v1/decks/{tagged}", headers=tagger["auth"]).json()["entries"] for v in e["vocab"]}

    def tag_op(surfaces: list[str], labels: list[str] | None, **extra) -> dict:
        return op(
            "practice.finished",
            deck_id=tagged,
            mode="tango_to_imi",
            completed_at=now().isoformat(),
            labels=labels,
            answers=[{"vocab_id": tag_words[s]["id"], "chosen_meaning": tag_words[s]["imi"]} for s in surfaces],
            **extra,
        )

    results = sync(tagger, [tag_op(["一", "一つ"], ["meishi"]), tag_op(["一日"], ["meishi"]), tag_op(["一つ"], ["counter", "x"])])["results"]
    assert [r["status"] for r in results] == ["applied", "rejected", "applied"], results
    print("words with one of the tags are graded; a word without them is refused, as outside the pool")

    # Homework set on a tag: the attempt must use exactly those tags.
    tag_class = client.post("/api/v1/classrooms", json={"name": "Tags 101"}, headers=tagger["auth"]).json()
    tag_pupil = register()
    client.post("/api/v1/classrooms/join", json={"join_code": tag_class["join_code"]}, headers=tag_pupil["auth"])
    client.put(f"/api/v1/classrooms/{tag_class['id']}/decks/{tagged}", headers=tagger["auth"])
    tag_homework = client.post(
        f"/api/v1/classrooms/{tag_class['id']}/assignments",
        json={"title": "Nouns", "kind": "deck_practice", "deck_id": tagged, "mode": "tango_to_imi",
              "question_count": 2, "labels": [" meishi ", "meishi"]},
        headers=tagger["auth"],
    )
    assert tag_homework.status_code == 201, tag_homework.text
    tag_homework = tag_homework.json()
    assert tag_homework["labels"] == ["meishi"], "tags cleaned and kept once"
    done = sync(tag_pupil, [
        tag_op(["一", "一つ"], ["meishi"], assignment_id=tag_homework["id"]),
        tag_op(["一", "一つ"], None, assignment_id=tag_homework["id"]),
    ])["results"]
    assert done[0]["status"] == "applied" and done[0]["submission"], done[0]
    assert done[1]["status"] == "rejected" and "other words" in done[1]["reason"], done[1]
    print(f"homework on a tag: filed; without the tag refused ({done[1]['reason']})")

    # -------------------------------------------------- a personal deck's lessons --
    print("\n--- practice limited to a personal deck's lesson ---")
    lessoned = client.post(
        "/api/v1/decks/import",
        json={
            "slug": "lessoned-sync",
            "title": "Lessoned",
            "entries": [
                {"kanji": "一", "lesson": "L1", "vocab": [{"tango": "一<いち>", "imi": "jedna"}]},
                {"kanji": "二", "lesson": "L2", "vocab": [{"tango": "二<に>", "imi": "dva"}]},
                {"kanji": "", "vocab": [
                    {"tango": "ちょっと", "imi": "trochu", "lesson": "L1"},
                    {"tango": "とても", "imi": "velmi", "lesson": "L2"},
                ]},
            ],
        },
        headers=tagger["auth"],
    ).json()["deck"]["id"]
    detail = client.get(f"/api/v1/decks/{lessoned}", headers=tagger["auth"]).json()
    l1 = detail["lessons"][0]["key"]
    lesson_words = {v["surface"]: v for e in detail["entries"] for v in e["vocab"]}

    def lesson_op(surfaces: list[str], keys: list[str] | None) -> dict:
        return op(
            "practice.finished",
            deck_id=lessoned,
            mode="tango_to_imi",
            completed_at=now().isoformat(),
            lesson_keys=keys,
            answers=[{"vocab_id": lesson_words[s]["id"], "chosen_meaning": lesson_words[s]["imi"]} for s in surfaces],
        )

    results = sync(tagger, [
        lesson_op(["一", "ちょっと"], [l1]),
        lesson_op(["とても"], [l1]),
        lesson_op(["二"], [l1]),
    ])["results"]
    assert [r["status"] for r in results] == ["applied", "rejected", "rejected"], results
    print("a lesson's kanji and its words without kanji are graded; another lesson's words are refused")

    # A deck built from it, in a lesson of its own: 二 and とても (L2's in the source).
    built = client.post(
        "/api/v1/decks/custom",
        json={
            "title": "Built in lessons",
            "sources": [{"deck_id": lessoned, "kanji": ["一", "二", ""]}],
            "lessons": [{"key": "new-1", "name": "Mine", "kanji": ["二"], "vocab_ids": [lesson_words["とても"]["id"]]}],
        },
        headers=tagger["auth"],
    )
    assert built.status_code == 201, built.text
    built_id = built.json()["deck"]["id"]
    mine = built.json()["lessons"][0]["key"]

    def built_op(surfaces: list[str], keys: list[str] | None) -> dict:
        return {**lesson_op(surfaces, keys), "deck_id": built_id}

    results = sync(tagger, [
        built_op(["二", "とても"], [mine]),
        built_op(["一"], [mine]),
        built_op(["ちょっと"], [mine]),
        built_op(["一"], [l1]),
    ])["results"]
    assert [r["status"] for r in results] == ["applied", "rejected", "rejected", "rejected"], results
    print("a built deck's own lesson is graded like a course's; its other words, and its sources' lessons, are refused")

    # ------------------------------------------------------------ guarding --
    assert client.post("/api/v1/sync", json={"operations": []}).status_code == 401
    too_many = client.post(
        "/api/v1/sync", json={"operations": [{}] * 201}, headers=student["auth"]
    )
    assert too_many.status_code == 422
    print("\nsync needs a signed-in user and caps a batch at 200 operations")

print("\nsync test: PASS")
