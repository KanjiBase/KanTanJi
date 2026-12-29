"""A game session without deck_ids is dealt from the decks practised most recently."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.db import models
from app.db.session import session_scope
from app.models.game import MAX_DECKS
from app.services.game_service import decks_to_deal

WORDS = {"L1": [("山", "やま", "hora"), ("川", "かわ", "řeka"), ("木", "き", "strom")]}
NOON = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)


def test_the_decks_practised_last_come_first_then_the_rest_as_listed():
    listed = ["a", "b", "c", "d", "e", "f", "g"]
    practised = {"f": NOON, "c": NOON - timedelta(days=3), "e": NOON - timedelta(hours=1)}
    assert decks_to_deal(listed, practised) == ["f", "e", "c", "a", "b"]
    assert MAX_DECKS == 5


def test_a_tie_keeps_the_listed_order():
    assert decks_to_deal(["a", "b", "c"], {"c": NOON, "b": NOON}) == ["b", "c", "a"]


def test_a_new_learner_gets_the_first_decks_listed():
    assert decks_to_deal(["a", "b", "c", "d", "e", "f"], {}) == ["a", "b", "c", "d", "e"]


async def dealt_from(session_id: str) -> set[str]:
    async with session_scope() as db:
        state = await db.scalar(select(models.GameSession.state).where(models.GameSession.id == uuid.UUID(session_id)))
    return {item["deck_id"] for item in state["items"]}


async def test_a_session_without_decks_is_dealt_from_the_one_just_practised(api, ext, register, course):
    auth = await register("student")
    played = await course(WORDS)
    first = await ext.post("/sessions", json={"deck_ids": [played["slug"]], "size": 1}, headers=auth)
    assert first.status_code == 201, first.text
    session = first.json()
    item = session["items"][0]["item"]
    question = (await ext.post(
        f"/sessions/{session['session_id']}/questions", json={"item": item, "skill": "meaning", "form": "choice"},
        headers=auth,
    )).json()
    await ext.post(
        f"/sessions/{session['session_id']}/answers",
        json={"question_id": question["question_id"], "option_id": question["options"][0]["id"]}, headers=auth,
    )
    assert (await ext.post(f"/sessions/{session['session_id']}/finish", headers=auth)).status_code == 200

    listed = [deck["id"] for deck in (await ext.get("/decks", headers=auth)).json()]
    expected = decks_to_deal(listed, {played["slug"]: NOON})
    assert expected[0] == played["slug"]

    again = await ext.post("/sessions", json={"size": 30}, headers=auth)
    assert again.status_code == 201, again.text
    dealt = await dealt_from(again.json()["session_id"])
    assert played["slug"] in dealt and dealt <= set(expected)


async def test_an_empty_list_of_decks_is_still_refused(api, ext, register):
    auth = await register("student")
    assert (await ext.post("/sessions", json={"deck_ids": []}, headers=auth)).status_code == 422
