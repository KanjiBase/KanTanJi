"""The schedule: what each answer does to it, and that it can always be worked
out again from the answers.

Those that go through the API need Postgres, migrated to head:
``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.services import fsrs
from tests.kantanji.migrating import needs_database

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[3] / "data" / "schedule-fixtures.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda case: case["name"])
def test_reviews_do_what_the_reference_does(case):
    memory = None
    for step in case["reviews"]:
        if memory is not None:
            assert fsrs.retrievability(memory, step["after_days"]) == pytest.approx(step["retrievability"])
        memory = fsrs.review(memory, step["rating"], step["after_days"])
        assert memory.stability == pytest.approx(step["stability"])
        assert memory.difficulty == pytest.approx(step["difficulty"])
        assert fsrs.interval(memory) == step["interval"]


def test_credit_is_a_rating():
    assert [fsrs.rating_of(credit) for credit in (0, 0.5, 1)] == ["again", "hard", "good"]


# -- worked out from the answers --------------------------------------------------
WORDS = {"L1": [("山", "やま", "hora"), ("川", "かわ", "řeka")]}


def _practice(deck: dict, at: datetime, **typed: str) -> dict:
    return {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "meaning_language": "cs",
        "deck_id": deck["slug"], "mode": "tango_to_reading", "completed_at": at.isoformat(),
        "answers": [{"vocab_id": deck["words"][word], "text": text} for word, text in typed.items()],
    }


async def _sync(api, auth, *operations: dict) -> None:
    response = await api.post("/sync", json={"operations": list(operations)}, headers=auth)
    assert {result["status"] for result in response.json()["results"]} == {"applied"}, response.text


async def _schedule(api, auth) -> dict:
    response = await api.get("/schedule", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def _history(deck: dict) -> list[dict]:
    now = datetime.now(timezone.utc)
    return [
        _practice(deck, now - timedelta(days=20), 山="やま", 川="かわ"),
        _practice(deck, now - timedelta(days=17), 山="やま", 川="やま"),
        _practice(deck, now - timedelta(days=2), 山="やな"),
    ]


@needs_database
async def test_every_exercise_feeds_the_schedule(api, register, course):
    auth, deck = await register("student"), await course(WORDS)
    await _sync(api, auth, *_history(deck))

    schedule = await _schedule(api, auth)
    states = {round(state["difficulty"], 9): state for state in schedule["states"]}
    assert schedule["last_cards_at"] is None
    assert {state["skill"] for state in schedule["states"]} == {"reading"}

    mountain = river = None
    for rating, days in (("good", 0), ("good", 3), ("hard", 15)):
        mountain = fsrs.review(mountain, rating, days)
    for rating, days in (("good", 0), ("again", 3)):
        river = fsrs.review(river, rating, days)
    for memory, reviews, lapses in ((mountain, 3, 0), (river, 2, 1)):
        state = states[round(memory.difficulty, 9)]
        assert state["stability"] == pytest.approx(memory.stability)
        assert (state["reviews"], state["lapses"]) == (reviews, lapses)


@needs_database
async def test_the_order_practice_arrives_in_does_not_matter(api, register, course):
    deck = await course(WORDS)
    seen = []
    for order in ((0, 1, 2), (2, 0, 1)):
        auth, history = await register("student"), _history(deck)
        for place in order:
            await _sync(api, auth, history[place])
        seen.append((await _schedule(api, auth))["states"])
    for one, other in zip(*seen, strict=True):
        assert one["stability"] == pytest.approx(other["stability"])
        assert (one["item"], one["reviews"], one["lapses"]) == (other["item"], other["reviews"], other["lapses"])


@needs_database
async def test_practice_sent_again_changes_nothing(api, register, course):
    auth, [first, *_] = await register("student"), _history(await course(WORDS))
    await _sync(api, auth, first)
    once = await _schedule(api, auth)
    await _sync(api, auth, first)
    assert await _schedule(api, auth) == once


@needs_database
async def test_answers_from_before_there_was_a_schedule_count(api, register, course):
    from sqlalchemy import delete

    from app.db import models
    from app.db.session import session_scope

    auth, deck = await register("student"), await course(WORDS)
    await _sync(api, auth, *_history(deck))
    before = await _schedule(api, auth)
    user_id = uuid.UUID((await api.get("/auth/me", headers=auth)).json()["id"])
    async with session_scope() as session:
        for table in (models.ItemSchedule, models.ScheduleBuild):
            await session.execute(delete(table).where(table.user_id == user_id))
    assert await _schedule(api, auth) == before


@needs_database
async def test_a_schedule_is_its_learners_own(api, register, course):
    practised, other = await register("student"), await register("student")
    await _sync(api, practised, *_history(await course(WORDS)))
    assert (await _schedule(api, other))["states"] == []
    assert (await api.get("/schedule")).status_code == 401


@needs_database
async def test_an_unchanged_schedule_is_not_sent_again(api, register, course):
    auth, history = await register("student"), _history(await course(WORDS))
    await _sync(api, auth, history[0])
    etag = {"If-None-Match": (await api.get("/schedule", headers=auth)).headers["etag"]}
    assert (await api.get("/schedule", headers={**auth, **etag})).status_code == 304
    await _sync(api, auth, history[1])
    assert (await api.get("/schedule", headers={**auth, **etag})).status_code == 200
