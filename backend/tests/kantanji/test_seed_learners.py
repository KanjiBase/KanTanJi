"""The demo learners of the guided classes (``python -m app.cli seed-learners``).

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

LESSONS = {
    key: [(kanji, "よみ", f"význam {kanji}")]
    for key, kanji in (("1", "一"), ("2", "二"), ("3", "三"), ("4", "四"), ("5", "五"))
}


async def _seed(first: dict, second: dict) -> dict:
    from app.core.config import get_settings
    from app.db import models
    from app.db.seed_learners import seed_learners
    from app.db.session import session_scope

    async with session_scope() as session:
        courses = [await session.get(models.Deck, deck["id"]) for deck in (first, second)]
        return await seed_learners(session, get_settings(), courses)


async def _sign_in(api, username: str) -> dict:
    from app.core.config import get_settings

    response = await api.post("/auth/login", json={"username": username, "password": get_settings().demo_password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def _where(api, username: str) -> tuple[dict, dict | None]:
    """Their choices, and the guided class they are in."""
    auth = await _sign_in(api, username)
    choices = {one["key"]: one["value"] for one in (await api.get("/preferences", headers=auth)).json()["preferences"]}
    rooms = [room for room in (await api.get("/classrooms", headers=auth)).json()["classrooms"] if room["public"]]
    return choices, (rooms[0] if rooms else None)


async def test_each_demo_learner_is_where_it_is_said_to_be_however_often_it_is_run(api, course):
    first, second = await course(LESSONS), await course({"A": [("山", "やま", "hora")]})
    for _ in range(2):
        result = await _seed(first, second)
    assert result["skipped"] == [] and len(result["learners"]) == 6

    choices, room = await _where(api, "learner_new")
    assert ("order" in choices, room) == (False, None)

    choices, room = await _where(api, "learner_order")
    assert (choices["order"]["deck_id"], room) == (first["slug"], None)

    choices, room = await _where(api, "learner_guided")
    assert (room["unit_title"], room["start_unit_id"], choices["focus"]["classroom_id"]) == ("Lesson 1", None, room["id"])

    _, room = await _where(api, "learner_passed")
    assert room["unit_title"] == "Lesson 3"

    _, room = await _where(api, "learner_placed")
    assert room["unit_title"] == "Lesson 4" and room["start_unit_id"]
    assert [study["lesson_keys"] for study in room["studies"] if study["before_start"]] == [["1", "2", "3"]]

    choices, room = await _where(api, "learner_other")
    assert choices["order"]["deck_id"] == second["slug"] and room["ordering"]["deck_id"] == first["slug"]


async def test_no_demo_learners_where_demo_accounts_are_off(api, course, monkeypatch):
    from app.core.config import get_settings

    deck = await course(LESSONS)
    monkeypatch.setenv("KANTANJI_SEED_DEMO_USER", "false")
    get_settings.cache_clear()
    with pytest.raises(RuntimeError):
        await _seed(deck, deck)
    get_settings.cache_clear()
