"""What a class studies: which decks and lessons, who sets it and who sees it.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

LESSONS = {
    "1": [("山", "やま", "hora")],
    "2": [("川", "かわ", "řeka")],
    "3": [("空", "そら", "obloha")],
}


async def _set(api, room: dict, *studies: dict, auth: dict | None = None):
    return await api.put(
        f"/classrooms/{room['id']}/studies", json={"studies": list(studies)}, headers=auth or room["teacher"]
    )


async def _listed(api, room: dict, who: str) -> dict:
    rooms = (await api.get("/classrooms", headers=room[who])).json()["classrooms"]
    return next(item for item in rooms if item["id"] == room["id"])


async def _lesson_keys(api, auth: dict, deck_id: str) -> list[str]:
    deck = (await api.get(f"/decks/{deck_id}", headers=auth)).json()
    return [lesson["key"] for lesson in deck["lessons"]]


async def test_a_class_studies_courses_in_order_with_their_lessons(api, classroom, course):
    first, second = await course(LESSONS), await course(LESSONS)
    response = await _set(
        api, classroom, {"deck_id": second["slug"]}, {"deck_id": first["slug"], "lesson_keys": ["3"]}
    )
    assert response.status_code == 200, response.text

    seen = await _listed(api, classroom, "student")
    assert [(s["deck_id"], s["lesson_keys"], s["available"]) for s in seen["studies"]] == [
        (second["slug"], None, True),
        (first["slug"], ["3"], True),
    ]
    assert seen["studies"][0]["titles"] == {"en": "Course"}
    assert seen["join_code"] is None
    assert seen["deck_ids"] == []

    # Set again, it replaces what was there.
    assert (await _set(api, classroom, {"deck_id": first["slug"], "lesson_keys": ["1", "2"]})).status_code == 200
    detail = (await api.get(f"/classrooms/{classroom['id']}", headers=classroom["student"])).json()
    assert [(s["deck_id"], s["lesson_keys"]) for s in detail["studies"]] == [(first["slug"], ["1", "2"])]


async def test_only_the_teacher_of_the_class_sets_it(api, classroom, course, register):
    deck = await course(LESSONS)
    study = {"deck_id": deck["slug"]}
    assert (await _set(api, classroom, study, auth=classroom["student"])).status_code == 403
    assert (await _set(api, classroom, study, auth=await register("teacher"))).status_code == 404
    assert (await _listed(api, classroom, "teacher"))["studies"] == []


async def test_studying_a_deck_of_ones_own_shares_it(api, classroom, own_deck):
    deck_id = await own_deck(classroom["teacher"])
    assert (await api.get(f"/decks/{deck_id}", headers=classroom["student"])).status_code == 404
    [first, _] = await _lesson_keys(api, classroom["teacher"], deck_id)

    assert (await _set(api, classroom, {"deck_id": deck_id, "lesson_keys": [first]})).status_code == 200
    assert (await api.get(f"/decks/{deck_id}", headers=classroom["student"])).status_code == 200
    assert (await _listed(api, classroom, "student"))["deck_ids"] == [deck_id]

    # No longer studied, it stays shared...
    assert (await _set(api, classroom)).json()["deck_ids"] == [deck_id]
    # ...and no longer shared, it is not studied.
    await _set(api, classroom, {"deck_id": deck_id})
    gone = await api.delete(f"/classrooms/{classroom['id']}/decks/{deck_id}", headers=classroom["teacher"])
    assert gone.status_code == 204
    seen = await _listed(api, classroom, "student")
    assert (seen["studies"], seen["deck_ids"]) == ([], [])


async def test_what_cannot_be_studied_is_refused_and_changes_nothing(api, classroom, course, own_deck, register):
    deck = await course(LESSONS)
    gone = await course(LESSONS, archived_at=datetime.now(timezone.utc))
    theirs = await own_deck(await register("teacher"))
    kept = {"deck_id": deck["slug"], "lesson_keys": ["1"]}
    assert (await _set(api, classroom, kept)).status_code == 200

    for refused in (
        [{"deck_id": theirs}],
        [{"deck_id": "no-such-deck"}],
        [{"deck_id": gone["slug"]}],
        [{"deck_id": deck["slug"], "lesson_keys": ["1", "99"]}],
        [{"deck_id": deck["slug"]}, {"deck_id": deck["slug"]}],
    ):
        response = await _set(api, classroom, *refused)
        assert response.status_code == 400, (refused, response.text)
    [study] = (await _listed(api, classroom, "teacher"))["studies"]
    assert (study["deck_id"], study["lesson_keys"]) == (deck["slug"], ["1"])


async def test_a_course_that_left_the_catalogue_stays_until_taken_out(api, classroom, course):
    from sqlalchemy import update

    from app.db import models
    from app.db.session import session_scope

    deck = await course(LESSONS)
    await _set(api, classroom, {"deck_id": deck["slug"]})
    async with session_scope() as session:
        await session.execute(
            update(models.Deck).where(models.Deck.id == deck["id"]).values(archived_at=datetime.now(timezone.utc))
        )
    [study] = (await _listed(api, classroom, "student"))["studies"]
    assert study["available"] is False
    assert (await _set(api, classroom, {"deck_id": deck["slug"], "lesson_keys": ["1"]})).status_code == 200


async def test_deleting_a_studied_deck_takes_it_out_of_the_class(api, classroom, own_deck):
    deck_id = await own_deck(classroom["teacher"])
    await _set(api, classroom, {"deck_id": deck_id})
    assert (await api.delete(f"/decks/{deck_id}", headers=classroom["teacher"])).status_code == 204
    assert (await _listed(api, classroom, "student"))["studies"] == []
