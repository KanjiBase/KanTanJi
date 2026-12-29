"""A game played on the device is handed in through the sync and counts as a game."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

LESSONS = {
    "L1": [("山", "やま", "hora"), ("川", "かわ", "řeka"), ("木", "き", "strom"), ("花", "はな", "květina")],
    "L2": [("水", "みず", "voda"), ("火", "ひ", "oheň")],
}


@pytest.fixture
def settings_env(monkeypatch):
    from app.core.config import get_settings

    def change(**values):
        for name, value in values.items():
            monkeypatch.setenv(f"KANTANJI_{name.upper()}", str(value))
        get_settings.cache_clear()

    yield change
    get_settings.cache_clear()


def game(deck, answers, **fields) -> dict:
    now = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    return {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "game": "tower", "deck_id": deck["slug"],
        "mode": "tango_to_imi", "meaning_language": "cs", "completed_at": now, "answers": answers, **fields,
    }


def right(deck, surface, options=4) -> dict:
    meaning = next(m for words in LESSONS.values() for s, _, m in words if s == surface)
    return {"vocab_id": deck["words"][surface], "chosen_meaning": meaning, "options": options}


async def sync(api, auth, operation) -> dict:
    response = await api.post("/sync", json={"operations": [operation]}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["results"][0]


async def bamboo(api, auth) -> int:
    return (await api.get("/garden", headers=auth)).json()["bamboo"]


async def test_a_game_from_the_device_pays_and_is_recorded_as_the_games(api, register, course):
    from sqlalchemy import select

    from app.db import models
    from app.db.session import session_scope

    auth, deck = await register("student"), await course(LESSONS)
    before = await bamboo(api, auth)
    operation = game(deck, [right(deck, "山"), right(deck, "川"), right(deck, "木")])
    result = await sync(api, auth, operation)
    assert result["status"] == "applied", result
    assert result["bamboo_awarded"] == 35 and await bamboo(api, auth) == before + 35
    async with session_scope() as db:
        rows = (await db.execute(
            select(models.AnswerEvent.source, models.AnswerEvent.app)
            .where(models.AnswerEvent.attempt_id == uuid.UUID(operation["op_id"]))
        )).all()
    assert rows == [("game", "tower")] * 3


@pytest.mark.parametrize(
    "answer", [{"options": None}, {"options": 8}], ids=["no options said", "more options than words"]
)
async def test_a_games_choice_must_say_what_it_offered(api, register, course, answer):
    auth, deck = await register("student"), await course(LESSONS)
    result = await sync(api, auth, game(deck, [{**right(deck, "山"), **answer}]))
    assert result["status"] != "applied"


async def test_a_pick_between_two_from_the_device_leaves_the_schedule_alone(api, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    result = await sync(api, auth, game(deck, [right(deck, "山", options=2)]))
    assert result["status"] == "applied" and result["bamboo_awarded"] == 5
    states = (await api.get("/schedule", headers=auth)).json()["states"]
    assert not states


async def test_games_on_the_device_share_the_days_game_bamboo(api, register, course, settings_env):
    settings_env(game_bamboo_per_day=40)
    auth, deck = await register("student"), await course(LESSONS)
    first = await sync(api, auth, game(deck, [right(deck, "山"), right(deck, "川"), right(deck, "木")]))
    second = await sync(api, auth, game(deck, [right(deck, "花"), right(deck, "水")]))
    assert (first["bamboo_awarded"], second["bamboo_awarded"]) == (35, 5)


async def test_a_game_is_no_homework(api, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    result = await sync(api, auth, game(deck, [right(deck, "山")], assignment_id=str(uuid.uuid4())))
    assert result["status"] != "applied"


async def test_practice_that_is_no_game_still_pays_as_before(api, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    operation = game(deck, [right(deck, "山", options=2), right(deck, "川", options=2)])
    del operation["game"]
    result = await sync(api, auth, operation)
    assert result["status"] == "applied" and result["bamboo_awarded"] == 20


async def test_game_answers_are_shown_apart_from_accuracy(api, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    await sync(api, auth, game(deck, [right(deck, "山"), right(deck, "川"), right(deck, "木", options=2)]))
    practice = game(deck, [{"vocab_id": deck["words"]["花"], "chosen_meaning": "voda"}])
    del practice["game"]
    await sync(api, auth, practice)

    report = (await api.get("/stats/me", headers=auth)).json()
    assert report["totals"]["answers"] == 1 and report["totals"]["accuracy"] == 0
    assert report["games"] == [{"app": "tower", "answers": 3}]

    games = (await api.get("/stats/me", params={"source": "game"}, headers=auth)).json()
    # The pick between two stays aside even here: it proves nothing.
    assert games["totals"]["answers"] == 2 and games["totals"]["accuracy"] == 1


async def test_payouts_at_the_same_moment_are_all_kept(api, register, course):
    import asyncio

    auth, deck = await register("student"), await course(LESSONS)
    before = await bamboo(api, auth)
    operations = [game(deck, [right(deck, surface)]) for surface in ("山", "川", "木", "花", "水")]
    for operation in operations[::2]:
        del operation["game"]
    results = await asyncio.gather(*(sync(api, auth, operation) for operation in operations))
    assert all(result["status"] == "applied" for result in results)
    assert await bamboo(api, auth) == before + sum(result["bamboo_awarded"] for result in results)



async def test_the_days_game_bamboo_does_not_follow_the_devices_clock(api, register, course, settings_env):
    settings_env(game_bamboo_per_day=40)
    auth, deck = await register("student"), await course(LESSONS)
    east = game(deck, [right(deck, "山"), right(deck, "川"), right(deck, "木")], utc_offset_minutes=14 * 60)
    west = game(deck, [right(deck, "花"), right(deck, "水")], utc_offset_minutes=-14 * 60)
    paid = [(await sync(api, auth, operation))["bamboo_awarded"] for operation in (east, west)]
    assert paid == [35, 5]


async def test_the_operation_a_device_game_hands_in_is_accepted(api, register, course):
    """The shape `frontend/src/games/api/local.ts` sends (`npm run check:game-api`)."""
    auth, deck = await register("student"), await course(LESSONS)
    now = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    answer = {**right(deck, "山"), "item": None, "deck_id": deck["slug"], "mode": "tango_to_imi"}
    typed = {
        "vocab_id": deck["words"]["川"], "deck_id": deck["slug"], "mode": "tango_to_reading", "text": "かわ",
    }
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "game": "tower",
        "decks": [{"deck_id": deck["slug"], "lesson_keys": None}], "meaning_language": "cs",
        "started_at": now, "completed_at": now, "utc_offset_minutes": 60, "answers": [answer, typed],
        "local_bamboo": 20, "local_game_bamboo": 20, "local_schedule": [],
    }
    result = await sync(api, auth, operation)
    assert result["status"] == "applied", result
    assert result["bamboo_awarded"] == 20


async def test_a_game_dated_in_the_past_counts_on_the_day_it_arrives(api, register, course, settings_env):
    settings_env(game_bamboo_per_day=40)
    auth, deck = await register("student"), await course(LESSONS)
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    east = (datetime.now(timezone(timedelta(hours=14))) + timedelta(seconds=1)).isoformat()
    old = game(deck, [right(deck, "山"), right(deck, "川"), right(deck, "木")], completed_at=yesterday)
    shifted = game(deck, [right(deck, "花"), right(deck, "水")], completed_at=east)
    paid = [(await sync(api, auth, operation))["bamboo_awarded"] for operation in (old, shifted)]
    assert paid == [35, 5]


async def test_a_game_may_ask_a_missed_word_again(api, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    missed = {"vocab_id": deck["words"]["山"], "chosen_meaning": "voda", "options": 4}
    result = await sync(api, auth, game(deck, [missed, right(deck, "山")]))
    assert result["status"] == "applied", result
    practice = game(deck, [missed, right(deck, "山")])
    del practice["game"]
    assert (await sync(api, auth, practice))["status"] == "rejected"


async def test_a_word_the_device_game_showed_first_counts_half(api, register, course):
    auth, deck = await register("student"), await course(LESSONS)
    result = await sync(api, auth, game(deck, [{**right(deck, "山"), "hinted": True}, right(deck, "川")]))
    assert result["status"] == "applied", result
    assert result["score"] == 1.5
