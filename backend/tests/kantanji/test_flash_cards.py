"""Flash cards: the learner says how well they knew each. That moves the
schedule, and neither what is paid nor anything that says how good somebody is.

Those that go through the API need Postgres, migrated to head:
``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.services.garden_service import cards_complete_day
from app.services.practice_payout import cards_payout
from tests.kantanji.migrating import needs_database

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[3] / "data" / "practice-payout-fixtures.json").read_text(encoding="utf-8")
)
NUMBERS = "一二三四五六七八九十"
WORDS = {"L1": [(char, "かな", f"number {place}") for place, char in enumerate(NUMBERS)]}


@pytest.mark.parametrize("case", FIXTURES["cards"], ids=lambda case: case["name"])
def test_cards_pay_by_how_many_not_how_well(case):
    rules = FIXTURES["card_rules"]
    before, count = case["before"], case["count"]
    paid = cards_payout(before, count, per_card=rules["card_bamboo"], paid_per_day=rules["cards_paid_per_day"])
    assert paid == case["pays"]
    assert cards_complete_day(before, count, rules["enough_for_the_day"]) == case["completes_day"]


@pytest.fixture
async def deck(course):
    """Ten kanji with a word each; the kanji have a meaning too."""
    from sqlalchemy import update

    from app.db import models
    from app.db.session import session_scope

    made = await course(WORDS)
    async with session_scope() as session:
        await session.execute(
            update(models.Kanji).where(models.Kanji.character.in_(list(NUMBERS))).values(meanings={"cs": "číslo"})
        )
    return made


def _cards(deck: dict, ratings: list[str], *, kanji: bool = False, **fields) -> dict:
    now = datetime.now(timezone.utc)
    items = [f"kanji:{char}" if kanji else f"word:{deck['words'][char]}" for char in NUMBERS]
    return {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "meaning_language": "cs",
        "completed_at": now.isoformat(), "utc_offset_minutes": 0, "decks": [{"deck_id": deck["slug"]}],
        "answers": [
            {"deck_id": deck["slug"], "mode": "card_meaning", "item": item, "rating": rating}
            for item, rating in zip(items, ratings)
        ],
        **fields,
    }


async def _sync(api, auth, operation: dict) -> tuple[dict, dict]:
    response = await api.post("/sync", json={"operations": [operation]}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["results"][0], response.json()["garden"]


@needs_database
async def test_a_set_of_not_yet_is_worth_as_much_as_one_of_got_it(api, register, deck):
    outcomes = []
    for rating in ("again", "good"):
        result, garden = await _sync(api, await register("student"), _cards(deck, [rating] * 10))
        assert result["status"] == "applied", result
        assert result["streak"]["became_complete"] and result["chest_awarded"]
        assert result["score"] is None, "a set of cards has no score"
        outcomes.append((result["bamboo_awarded"], garden["bamboo"], garden["streak_days"], garden["owned_chests"]))
    assert outcomes[0] == outcomes[1]
    assert outcomes[0][0] == 50


@needs_database
async def test_a_day_pays_only_so_many_cards_and_one_chest(api, register, deck):
    auth = await register("student")
    results = [(await _sync(api, auth, _cards(deck, ["good"] * 10)))[0] for _ in range(3)]
    assert [result["bamboo_awarded"] for result in results] == [50, 50, 0]
    assert [bool(result["chest_awarded"]) for result in results] == [True, False, False]


@needs_database
async def test_stopping_early_and_coming_back_completes_the_day(api, register, deck):
    auth = await register("student")
    first, _ = await _sync(api, auth, _cards(deck, ["good"] * 3))
    assert first["streak"] is None and first["bamboo_awarded"] == 15
    second, garden = await _sync(api, auth, _cards(deck, ["again"] * 2))
    assert second["streak"]["became_complete"] and second["chest_awarded"]
    assert garden["streak_days"][-1]["cards"] == 5


@needs_database
async def test_cards_move_the_schedule_of_words_and_kanji(api, register, deck):
    auth = await register("student")
    for kanji in (False, True):
        await _sync(api, auth, _cards(deck, ["again", "hard", "good"], kanji=kanji))
    schedule = (await api.get("/schedule", headers=auth)).json()
    states = {state["item"]: state for state in schedule["states"]}
    assert {item for item in states if item.startswith("kanji:")} == {"kanji:一", "kanji:二", "kanji:三"}
    assert states["kanji:一"]["stability"] < states["kanji:二"]["stability"] < states["kanji:三"]["stability"]
    assert len(states) == 6
    assert schedule["last_cards_at"] is not None


@needs_database
async def test_what_learners_say_of_themselves_is_not_how_good_they_are(api, deck, classroom, study):
    student, teacher, room = classroom["student"], classroom["teacher"], f"/stats/classrooms/{classroom['id']}"
    await study(classroom, {"deck_id": deck["slug"]})
    await _sync(api, student, _cards(deck, ["good"] * 10))
    for _ in range(10):
        await _sync(api, student, _cards(deck, ["again"]))

    mine = (await api.get("/stats/me", headers=student)).json()
    assert (mine["totals"]["answers"], mine["totals"]["accuracy"]) == (0, None)
    assert (mine["kanji"], mine["words"], mine["modes"], mine["mistakes"]) == ([], [], [], [])
    assert (mine["totals"]["streak"], mine["totals"]["active_days"]) == (1, 1), "but it is practice"

    [row] = (await api.get(room, headers=teacher)).json()["students"]
    assert row["accuracy"] is None and row["last_at"] and "inactive" not in row["flags"]

    [unit] = (await api.get(f"/classrooms/{classroom['id']}/curriculum", headers=student)).json()["units"]
    assert unit["items"][0]["done"] == 0, "Got it is no proof for the teacher"

    collection = (await api.get("/cards", headers=student)).json()
    assert collection["practice_waiting"] == 0


REFUSED = {
    "a card without a rating": lambda op, deck: op["answers"][0].pop("rating"),
    "a rating there is not": lambda op, deck: op["answers"][0].update(rating="easy"),
    "a rating of a graded exercise": lambda op, deck: op["answers"][0].update(mode="tango_to_reading", text="かな"),
    "cards among graded exercises": lambda op, deck: op["answers"].append(
        {"deck_id": deck["slug"], "mode": "tango_to_reading", "vocab_id": deck["words"]["十"], "text": "かな"}
    ),
    "a kanji the deck does not teach": lambda op, deck: op["answers"][0].update(item="kanji:学"),
    "a kanji called a word": lambda op, deck: op["answers"][0].update(item="word:一"),
    "the same card twice": lambda op, deck: op["answers"].append(dict(op["answers"][0])),
}


@needs_database
@pytest.mark.parametrize("change", REFUSED.values(), ids=REFUSED.keys())
async def test_a_set_that_does_not_add_up_is_refused_whole(api, register, deck, change):
    auth, operation = await register("student"), _cards(deck, ["good"] * 5)
    change(operation, deck)
    result, _ = await _sync(api, auth, operation)
    assert result["status"] == "rejected" and result["bamboo_awarded"] == 0, result
    assert (await api.get("/schedule", headers=auth)).json()["states"] == []


@needs_database
async def test_a_class_cannot_set_flash_cards(api, classroom, deck):
    room, teacher = f"/classrooms/{classroom['id']}", classroom["teacher"]
    step = {"kind": "exercise", "deck_id": deck["slug"], "settings": {"mode": "card_meaning"}}
    unit = await api.post(f"{room}/units", json={"title": "Unit", "items": [step]}, headers=teacher)
    assert unit.status_code == 400 and "Flash cards" in unit.text, unit.text
    session = await api.post("/quiz/sessions", json={"deck_id": deck["slug"], "mode": "card_meaning"})
    assert session.status_code == 400, "and the server does not play them"
