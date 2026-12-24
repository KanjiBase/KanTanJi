"""Starred words and kanji, the same on every device: the newest change of each wins.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

NOW = datetime.now(timezone.utc)


def _star(item: str, starred: bool = True, *, at: datetime = NOW) -> dict:
    return {
        "op_id": str(uuid.uuid4()), "kind": "favourite.set",
        "item": item, "starred": starred, "changed_at": at.isoformat(),
    }


async def _sync(api, auth, *operations: dict) -> list[dict]:
    response = await api.post("/sync", json={"operations": list(operations)}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["results"]


async def _stored(api, auth) -> dict[str, bool]:
    response = await api.get("/favourites", headers=auth)
    assert response.status_code == 200, response.text
    return {one["item"]: one["starred"] for one in response.json()["favourites"]}


@pytest.mark.parametrize("newest_first", [False, True])
async def test_the_newest_change_of_an_item_wins(api, register, newest_first):
    auth = await register("student")
    older, newer = _star("word:gakkou", at=NOW - timedelta(hours=1)), _star("word:gakkou", False)
    for operation in (newer, older) if newest_first else (older, newer):
        [result] = await _sync(api, auth, operation)
        assert result["status"] == "applied", result
    assert await _stored(api, auth) == {"word:gakkou": False}


async def test_stars_given_on_two_offline_devices_are_both_kept(api, register):
    auth = await register("student")
    await _sync(api, auth, _star("kanji:学"))
    await _sync(api, auth, _star("word:gakkou", at=NOW - timedelta(days=1)))
    assert await _stored(api, auth) == {"kanji:学": True, "word:gakkou": True}


async def test_sending_it_again_changes_nothing(api, register):
    auth = await register("student")
    star = _star("kanji:学", at=NOW - timedelta(minutes=2))
    await _sync(api, auth, star, _star("kanji:学", False, at=NOW - timedelta(minutes=1)))
    [again] = await _sync(api, auth, star)
    assert (again["status"], again["replayed"]) == ("applied", True)
    assert await _stored(api, auth) == {"kanji:学": False}


async def test_a_clock_running_ahead_does_not_win_forever(api, register):
    auth = await register("student")
    await _sync(api, auth, _star("kanji:学", at=NOW + timedelta(days=400)))
    await _sync(api, auth, _star("kanji:学", False, at=datetime.now(timezone.utc)))
    assert await _stored(api, auth) == {"kanji:学": False}


async def test_only_a_word_or_a_kanji_can_be_starred(api, register):
    auth = await register("student")
    results = await _sync(api, auth, _star("学"), _star("deck:1"), _star("word:"), _star("word:" + "x" * 100), _star("kanji:学"))
    assert [one["status"] for one in results] == ["rejected"] * 4 + ["applied"]


async def test_an_account_can_star_only_so_many(api, register, monkeypatch):
    from app.services import favourite_service

    monkeypatch.setattr(favourite_service, "MAX_FAVOURITES", 2)
    auth = await register("student")
    results = await _sync(api, auth, _star("kanji:一"), _star("kanji:二"), _star("kanji:三"))
    assert [one["status"] for one in results] == ["applied", "applied", "rejected"]
    # What is there can still be changed.
    [off] = await _sync(api, auth, _star("kanji:一", False, at=datetime.now(timezone.utc)))
    assert off["status"] == "applied"


async def test_stars_are_their_owners_alone(api, register):
    auth, other = await register("student"), await register("student")
    await _sync(api, auth, _star("kanji:学"))
    assert await _stored(api, other) == {}
    assert (await api.get("/favourites")).status_code == 401
