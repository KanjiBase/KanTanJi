"""Collectible cards as a game: a card follows how well its kanji is known, a
lesson's set pays once per tier, a wanted card each day, and karuta.

Those that go through the API need Postgres, migrated to head:
``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import json
import random
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.cards import CardDefinition
from app.services.chest_service import ChestService
from app.services.memory_levels import STEPS, level_of
from tests.kantanji.migrating import needs_database

DATA = Path(__file__).resolve().parents[3] / "data"
MEMORY = json.loads((DATA / "memory-fixtures.json").read_text(encoding="utf-8"))


def test_the_steps_are_the_devices():
    assert list(STEPS) == MEMORY["steps"]


@pytest.mark.parametrize("case", MEMORY["cases"], ids=lambda case: str(case["stability"]))
def test_a_memory_step_goes_by_how_long_it_lasts(case):
    assert level_of(case["stability"]) == case["level"]


def _card(face: str) -> CardDefinition:
    return CardDefinition(id=f"kanji:{face}", kind="kanji", face=face)


def test_a_chest_brings_a_kanji_learned_and_not_collected_while_there_is_one():
    pool = [_card(face) for face in "一二三四五六七八九十"]
    chests = ChestService(None, None, None, SimpleNamespace(card_learned_bias=1.0), rng=random.Random(7))
    picks = {chests._pick_card(pool, had={"kanji:二"}, levels={"一": 1, "二": 3}).face for _ in range(200)}
    assert picks == {"一"}


def test_once_every_learned_kanji_is_collected_a_chest_brings_another_copy_of_one():
    pool = [_card(face) for face in "一二三四五六七八九十"]
    chests = ChestService(None, None, None, SimpleNamespace(card_learned_bias=1.0), rng=random.Random(3))
    picks = {chests._pick_card(pool, had={"kanji:一", "kanji:二"}, levels={"一": 1, "二": 3}).face for _ in range(200)}
    # Never a kanji not learned yet, which a karuta table could not use.
    assert picks == {"一", "二"}


def test_a_lower_bias_leaves_room_for_any_kanji():
    pool = [_card(face) for face in "一二三四五六七八九十"]
    chests = ChestService(None, None, None, SimpleNamespace(card_learned_bias=0.5), rng=random.Random(7))
    picks = [chests._pick_card(pool, had={"kanji:二"}, levels={"一": 1, "二": 3}).face for _ in range(2000)]
    # Half the time 一 (learned, missing), the other half any of ten: 0.5 + 0.05.
    assert 0.5 < picks.count("一") / len(picks) < 0.6


def test_with_nothing_learned_a_chest_draws_from_the_whole_pool():
    pool = [_card(face) for face in "一二三"]
    chests = ChestService(None, None, None, SimpleNamespace(card_learned_bias=1.0), rng=random.Random(1))
    assert {chests._pick_card(pool, had=set(), levels={}).face for _ in range(200)} == {"一", "二", "三"}


NUMBERS = "一二三"
WORDS = {"L1": [("一人", "ひとり", "jeden člověk"), ("二", "に", "dva"), ("三", "さん", "tři")]}


async def _user_id(api, auth: dict) -> uuid.UUID:
    return uuid.UUID((await api.get("/auth/me", headers=auth)).json()["id"])


async def _know(user_id: uuid.UUID, item: str, stability: float) -> None:
    from app.db import models
    from app.db.session import session_scope

    async with session_scope() as session:
        session.add(models.ItemSchedule(
            user_id=user_id, item=item, skill="meaning", stability=stability, difficulty=5.0,
            last_reviewed_at=datetime.now(timezone.utc), reviews=3, lapses=0,
        ))


async def _give(user_id: uuid.UUID, card_id: str, rarity: str, count: int) -> None:
    from app.db import models
    from app.db.session import session_scope

    async with session_scope() as session:
        session.add(models.UserCard(user_id=user_id, card_id=card_id, rarity=rarity, count=count))


async def _cards(api, auth: dict) -> dict[str, dict]:
    response = await api.get("/cards", headers=auth)
    assert response.status_code == 200, response.text
    return {card["id"]: card for card in response.json()["cards"]}


@needs_database
async def test_a_card_shows_how_well_its_kanji_is_known_by_itself_or_through_its_words(api, register, course):
    deck = await course(WORDS)
    auth = await register("student")
    user = await _user_id(api, auth)
    await _know(user, "kanji:三", 25)
    await _know(user, f"word:{deck['words']['一人']}", 8)

    cards = await _cards(api, auth)
    assert cards["kanji:三"]["level"] == 3
    assert cards["kanji:一"]["level"] == 2, "a word written with the kanji counts for it"
    assert cards["kanji:二"]["level"] == 0
    assert cards["kanji:二"]["combine_need"] == 3


@needs_database
async def test_a_mastered_kanji_combines_with_one_copy_fewer(api, register, course):
    await course(WORDS)
    auth = await register("student")
    user = await _user_id(api, auth)
    await _give(user, "kanji:一", "common", 2)
    await _give(user, "kanji:二", "common", 2)
    await _know(user, "kanji:一", 120)

    assert (await _cards(api, auth))["kanji:一"]["combine_need"] == 2
    made = await api.post("/cards/combine", json={"card_id": "kanji:一", "rarity": "common"}, headers=auth)
    assert made.status_code == 200, made.text
    assert made.json()["made"] == "rare"
    assert made.json()["card"]["owned"] == {"rare": 1}

    refused = await api.post("/cards/combine", json={"card_id": "kanji:二", "rarity": "common"}, headers=auth)
    assert refused.status_code == 400, "a kanji not mastered still takes three"


# Kanji no other test's course teaches: a card's set is the first course's that does.
LESSONS = {"L1": [("鰯", "いわし", "sardinka"), ("鰹", "かつお", "tuňák")], "L2": [("鱈", "たら", "treska")]}


async def _claim_sets(api, auth: dict) -> list[dict]:
    response = await api.post("/cards/sets/claim", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["claimed"]


async def _owned_chests(api, auth: dict) -> dict[str, int]:
    return (await api.get("/garden/chests", headers=auth)).json()["owned"]


@needs_database
async def test_a_lessons_set_pays_each_tier_once(api, register, course):
    deck = await course(LESSONS)
    auth = await register("student")
    user = await _user_id(api, auth)
    first = f"{deck['slug']}/L1"

    sets = {item["key"]: item for item in (await api.get("/cards", headers=auth)).json()["sets"]}
    assert sets[first]["total"] == 2 and sets[f"{deck['slug']}/L2"]["total"] == 1
    assert sets[first]["ready"] == [] and await _claim_sets(api, auth) == []

    await _give(user, "kanji:鰯", "common", 1)
    await _give(user, "kanji:鰹", "common", 1)
    before = await _owned_chests(api, auth)
    paid = await _claim_sets(api, auth)
    assert [(item["set"]["key"], item["tier"], item["chest"]) for item in paid] == [(first, "gathered", "cards")]
    assert (await _owned_chests(api, auth)).get("cards", 0) == before.get("cards", 0) + 1
    assert await _claim_sets(api, auth) == [], "a tier pays once"

    await _give(user, "kanji:鰯", "rare", 1)
    await _give(user, "kanji:鰹", "epic", 1)
    assert [item["tier"] for item in await _claim_sets(api, auth)] == ["polished"]
    sets = {item["key"]: item for item in (await api.get("/cards", headers=auth)).json()["sets"]}
    assert sets[first]["claimed"] == ["gathered", "polished"] and sets[first]["ready"] == []


@needs_database
async def test_a_mastered_set_needs_no_cards_only_knowing_its_kanji(api, register, course):
    deck = await course(LESSONS)
    auth = await register("student")
    await _know(await _user_id(api, auth), "kanji:鱈", 200)
    paid = await _claim_sets(api, auth)
    assert [(item["set"]["key"], item["tier"], item["chest"]) for item in paid] == [
        (f"{deck['slug']}/L2", "mastered", None)
    ]


async def _right_answer(user_id: uuid.UUID, kanji: str, at: datetime) -> None:
    from app.db import models
    from app.db.session import session_scope

    async with session_scope() as session:
        session.add(models.AnswerEvent(
            user_id=user_id, answered_at=at, source="practice", attempt_id=uuid.uuid4(),
            mode="tango_to_imi", word=kanji, kanji=[kanji], credit=1.0,
        ))


@needs_database
async def test_the_wanted_card_is_earned_by_a_days_practice_and_gone_the_next(api, register, course):
    from datetime import timedelta

    from app.core.config import get_settings
    from app.db.session import session_scope
    from app.services.card_service import CardService
    from app.services.card_wish import CardWishes

    deck = await course(WORDS)
    auth = await register("student")
    user = await _user_id(api, auth)
    await _know(user, f"word:{deck['words']['二']}", 3)

    wanted = (await api.get("/cards", headers=auth)).json()["wanted"]
    assert wanted["card"]["id"] == "kanji:二", "a kanji already practised is wanted first"
    assert (wanted["progress"], wanted["need"], wanted["ready"], wanted["rarity"]) == (0, 5, False, "rare")

    now = datetime.now(timezone.utc)
    for _ in range(4):
        await _right_answer(user, "二", now)
    await _right_answer(user, "二", now - timedelta(days=2))
    assert (await api.get("/cards", headers=auth)).json()["wanted"]["progress"] == 4, "only today counts"
    await _right_answer(user, "二", now)
    assert (await api.get("/cards", headers=auth)).json()["wanted"]["ready"]

    claimed = (await api.post("/cards/practice/claim", headers=auth)).json()["cards"]
    assert [(item["card"]["id"], item["rarity"], item["wanted"], item["new"]) for item in claimed] == [
        ("kanji:二", "rare", True, True)
    ]
    assert (await _cards(api, auth))["kanji:二"]["owned"] == {"rare": 1}
    after = (await api.get("/cards", headers=auth)).json()["wanted"]
    assert after["card"]["id"] == "kanji:二" and after["claimed"] and not after["ready"]
    assert (await api.post("/cards/practice/claim", headers=auth)).json()["cards"] == [], "claimed once"

    async with session_scope() as session:
        settings = get_settings()
        tomorrow = await CardWishes(session, CardService(session, settings), settings).today(
            str(user), 0, now=now + timedelta(days=1)
        )
    assert tomorrow is not None and tomorrow.card.id != "kanji:二" and not tomorrow.claimed


@needs_database
async def test_combining_a_card_away_keeps_it_from_being_wanted(api, register, course):
    from datetime import timedelta

    from app.core.config import get_settings
    from app.db import models
    from app.db.session import session_scope
    from app.services.card_service import CardService
    from app.services.card_wish import CardWishes

    await course(WORDS)
    auth = await register("student")
    user = await _user_id(api, auth)
    async with session_scope() as session:
        session.add(models.UserCard(
            user_id=user, card_id="kanji:二", rarity="common", count=3,
            first_at=datetime.now(timezone.utc) - timedelta(days=3),
        ))
    await _know(user, "kanji:二", 3)
    made = await api.post("/cards/combine", json={"card_id": "kanji:二", "rarity": "common"}, headers=auth)
    assert made.status_code == 200, made.text

    async with session_scope() as session:
        settings = get_settings()
        wish = await CardWishes(session, CardService(session, settings), settings).today(str(user), 0)
    assert wish is not None and wish.card.id != "kanji:二"


TEN = "一二三四五六七八九十"


async def _finish(api, auth: dict, taken: list[str], round_id: str | None = None):
    return await api.post(
        "/cards/karuta/finish",
        json={"round_id": round_id or str(uuid.uuid4()), "taken": taken, "utc_offset_minutes": 0},
        headers=auth,
    )


@needs_database
async def test_a_karuta_round_pays_for_finishing_once_and_up_to_a_number_a_day(api, register, course, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setenv("KANTANJI_KARUTA_ROUNDS_PAID_PER_DAY", "2")
    get_settings.cache_clear()
    await course({"L1": [(char, "かな", char) for char in TEN]})
    auth = await register("student")
    user = await _user_id(api, auth)
    for char in TEN:
        await _give(user, f"kanji:{char}", "common", 1)
        await _know(user, f"kanji:{char}", 150 if char == "一" else 3)
    taken = [f"kanji:{char}" for char in TEN]
    balance = (await api.get("/garden/chests", headers=auth)).json()["bamboo"]

    round_id = str(uuid.uuid4())
    first = await _finish(api, auth, taken, round_id)
    assert first.status_code == 200, first.text
    body = first.json()
    assert (body["bamboo"], body["mastered"], body["paid"], body["rounds_left"]) == (22, 1, True, 1)
    assert body["balance"] == balance + 22

    again = (await _finish(api, auth, taken, round_id)).json()
    assert again == body, "a retried round answers the same"
    assert (await api.get("/garden/chests", headers=auth)).json()["bamboo"] == balance + 22, "and pays once"

    assert (await _finish(api, auth, taken)).json()["paid"]
    late = (await _finish(api, auth, taken)).json()
    assert (late["paid"], late["bamboo"], late["rounds_left"]) == (False, 0, 0)


@needs_database
async def test_karuta_takes_only_your_own_cards_a_whole_round_of_them(api, register, course):
    await course({"L1": [(char, "かな", char) for char in TEN]})
    auth = await register("student")
    user = await _user_id(api, auth)
    for char in TEN[:9]:
        await _give(user, f"kanji:{char}", "common", 1)
        await _know(user, f"kanji:{char}", 3)
    nine = [f"kanji:{char}" for char in TEN[:9]]
    assert (await _finish(api, auth, nine)).status_code == 400, "a round not finished"
    assert (await _finish(api, auth, [*nine, "kanji:十"])).status_code == 400, "a card not owned"
    assert (await _finish(api, auth, [*nine, nine[0]])).status_code == 400, "a card taken twice"


@needs_database
async def test_karuta_plays_only_cards_whose_kanji_have_been_practised(api, register, course):
    await course({"L1": [(char, "かな", char) for char in TEN]})
    auth = await register("student")
    user = await _user_id(api, auth)
    for char in TEN:
        await _give(user, f"kanji:{char}", "common", 1)
    for char in TEN[:9]:
        await _know(user, f"kanji:{char}", 3)
    taken = [f"kanji:{char}" for char in TEN]
    # 十 came from a chest but was never practised: a call for it could not be answered.
    assert (await _finish(api, auth, taken)).status_code == 400
    await _know(user, "kanji:十", 3)
    assert (await _finish(api, auth, taken)).status_code == 200
