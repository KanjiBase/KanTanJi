"""What a class studies, worked out from the units of its curriculum open by now.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

LESSONS = {
    "1": [("山", "やま", "hora")],
    "2": [("川", "かわ", "řeka")],
    "3": [("空", "そら", "obloha")],
}


def _day(offset: int) -> dict:
    return {"opening": "at", "opens_at": (datetime.now(timezone.utc) + timedelta(days=offset)).isoformat()}


def _lessons(deck: dict, *keys: str) -> dict:
    return {"kind": "lessons", "deck_id": deck["slug"], "lesson_keys": list(keys) or None}


async def _listed(api, room: dict, who: str = "student") -> dict:
    rooms = (await api.get("/classrooms", headers=room[who])).json()["classrooms"]
    return next(item for item in rooms if item["id"] == room["id"])


def _of(studies: list[dict]) -> list[tuple]:
    return [(item["deck_id"], item["lesson_keys"]) for item in studies]


async def test_the_open_units_add_up_and_the_last_to_open_is_where_the_class_is(api, classroom, course, plan):
    first, second = await course(LESSONS), await course(LESSONS)
    await plan(
        classroom,
        {"title": "One", "items": [_lessons(first, "1")], **_day(-14)},
        {"title": "Two", "items": [_lessons(second), _lessons(first, "2", "1")], **_day(-7)},
        {"title": "Three", "items": [_lessons(first, "3")], **_day(7)},
    )
    seen = await _listed(api, classroom)
    assert _of(seen["studies"]) == [(first["slug"], ["1", "2"]), (second["slug"], None)]
    assert _of(seen["current"]) == [(second["slug"], None), (first["slug"], ["2", "1"])]
    assert (seen["unit_title"], seen["join_code"], seen["deck_ids"]) == ("Two", None, [])
    assert seen["next_opening_at"] is not None and seen["unit_count"] == 3
    assert seen["studies"][0]["titles"] == {"en": "Course"}


async def test_with_everything_open_at_once_the_class_starts_at_the_beginning(api, classroom, course, plan):
    deck = await course(LESSONS)
    await plan(
        classroom,
        {"title": "Hello", "items": [{"kind": "note", "text": "Welcome"}]},
        *({"title": key, "items": [_lessons(deck, key)]} for key in LESSONS),
    )
    seen = await _listed(api, classroom)
    # Practise needs lessons, and the first unit has none.
    assert (seen["unit_title"], _of(seen["current"])) == ("Hello", [(deck["slug"], ["1"])])
    assert _of(seen["studies"]) == [(deck["slug"], ["1", "2", "3"])]


async def test_the_whole_deck_in_one_unit_is_the_whole_deck(api, classroom, course, plan):
    deck = await course(LESSONS)
    await plan(classroom, {"items": [_lessons(deck, "1")]}, {"items": [_lessons(deck)]})
    assert _of((await _listed(api, classroom))["studies"]) == [(deck["slug"], None)]


async def test_a_deck_of_ones_own_is_shared_with_the_class(api, classroom, own_deck, study):
    deck_id = await own_deck(classroom["teacher"])
    assert (await api.get(f"/decks/{deck_id}", headers=classroom["student"])).status_code == 404
    await study(classroom, {"deck_id": deck_id})
    assert (await api.get(f"/decks/{deck_id}", headers=classroom["student"])).status_code == 200

    # Taken out, it stays shared; no longer shared, it is taken out.
    await study(classroom)
    assert (await _listed(api, classroom))["deck_ids"] == [deck_id]
    await study(classroom, {"deck_id": deck_id})
    gone = await api.delete(f"/classrooms/{classroom['id']}/decks/{deck_id}", headers=classroom["teacher"])
    assert gone.status_code == 204
    seen = await _listed(api, classroom)
    assert (seen["studies"], seen["deck_ids"]) == ([], [])


async def test_what_cannot_be_studied_is_refused_and_changes_nothing(
    api, classroom, course, own_deck, register, study
):
    deck = await course(LESSONS)
    gone = await course(LESSONS, archived_at=datetime.now(timezone.utc))
    theirs = await own_deck(await register("teacher"))
    [unit] = (await study(classroom, {"deck_id": deck["slug"], "lesson_keys": ["1"]}))["units"]

    for refused in (
        {"deck_id": theirs},
        {"deck_id": "no-such-deck"},
        {"deck_id": gone["slug"]},
        {"deck_id": deck["slug"], "lesson_keys": ["1", "99"]},
    ):
        response = await api.put(
            f"/classrooms/{classroom['id']}/units/{unit['id']}",
            json={"title": "Changed", "items": [{"kind": "lessons", **refused}]},
            headers=classroom["teacher"],
        )
        assert response.status_code == 400, (refused, response.text)
    seen = await _listed(api, classroom, "teacher")
    assert (seen["unit_title"], _of(seen["studies"])) == ("Unit", [(deck["slug"], ["1"])])


async def test_a_course_that_left_the_catalogue_stays_until_taken_out(api, classroom, course, study):
    from sqlalchemy import update

    from app.db import models
    from app.db.session import session_scope

    deck = await course(LESSONS)
    [unit] = (await study(classroom, {"deck_id": deck["slug"]}))["units"]
    async with session_scope() as session:
        await session.execute(
            update(models.Deck).where(models.Deck.id == deck["id"]).values(archived_at=datetime.now(timezone.utc))
        )
    [studied] = (await _listed(api, classroom))["studies"]
    assert studied["available"] is False
    kept = await api.put(
        f"/classrooms/{classroom['id']}/units/{unit['id']}",
        json={"title": "Unit", "items": [_lessons(deck, "1")]},
        headers=classroom["teacher"],
    )
    assert kept.status_code == 200, kept.text


async def test_deleting_a_studied_deck_takes_it_out_of_the_class(api, classroom, own_deck, study):
    deck_id = await own_deck(classroom["teacher"])
    await study(classroom, {"deck_id": deck_id})
    assert (await api.delete(f"/decks/{deck_id}", headers=classroom["teacher"])).status_code == 204
    assert (await _listed(api, classroom))["studies"] == []
