"""A game's own save: versioned, so two devices never overwrite each other unseen."""

from __future__ import annotations

import asyncio

import pytest

from app.services.game_catalogs import Catalog

SAVE = "/apps/yashiro/save"


@pytest.fixture
def tower(api, monkeypatch):
    """A second known game, "tower", with an empty shop."""
    state = api._transport.app.state
    monkeypatch.setattr(state, "game_catalogs", {**state.game_catalogs, "tower": Catalog(app="tower", items={})})


async def token(api, auth, scopes, app="yashiro") -> dict:
    made = await api.post(
        "/tokens", json={"name": "Game", "app": app, "scopes": scopes, "password": "password123"}, headers=auth
    )
    assert made.status_code == 201, made.text
    return {"Authorization": f"Bearer {made.json()['secret']}"}


async def test_before_the_first_save_there_is_an_empty_one(api, ext, register):
    auth = await register("student")
    found = await ext.get(SAVE, headers=auth)
    assert found.status_code == 200, found.text
    assert found.json() == {"version": 0, "data": {}, "updated_at": None}


async def test_a_save_is_read_back_with_its_version(api, ext, register):
    auth = await register("student")
    data = {"stars": {"bamboo_grove": 3}, "maps": ["bamboo_grove", "mountain_pass"], "calm": True}
    saved = await ext.put(SAVE, json={"version": 0, "data": data}, headers=auth)
    assert saved.status_code == 200, saved.text
    assert saved.json()["version"] == 1 and saved.json()["updated_at"]
    found = (await ext.get(SAVE, headers=auth)).json()
    assert found["version"] == 1 and found["data"] == data and found["updated_at"] == saved.json()["updated_at"]
    assert (await ext.put(SAVE, json={"version": 1, "data": {}}, headers=auth)).json()["version"] == 2


async def test_a_save_from_an_old_version_gets_the_stored_one_back(api, ext, register):
    auth = await register("student")
    await ext.put(SAVE, json={"version": 0, "data": {"stars": 1}}, headers=auth)
    await ext.put(SAVE, json={"version": 1, "data": {"stars": 2}}, headers=auth)
    stale = await ext.put(SAVE, json={"version": 1, "data": {"stars": 0}}, headers=auth)
    assert stale.status_code == 409
    body = stale.json()
    assert body["detail"] and body["version"] == 2 and body["data"] == {"stars": 2} and body["updated_at"]
    assert (await ext.get(SAVE, headers=auth)).json()["data"] == {"stars": 2}


async def test_two_first_saves_at_once_keep_one(api, ext, register):
    auth = await register("student")
    results = await asyncio.gather(
        *(ext.put(SAVE, json={"version": 0, "data": {"device": name}}, headers=auth) for name in ("a", "b"))
    )
    assert sorted(result.status_code for result in results) == [200, 409]
    assert (await ext.get(SAVE, headers=auth)).json()["version"] == 1


async def test_a_save_is_at_most_32_kb(api, ext, register):
    auth = await register("student")
    # {"x":"…"} is 8 bytes around the text.
    fits = {"x": "a" * (32 * 1024 - 8)}
    assert (await ext.put(SAVE, json={"version": 0, "data": fits}, headers=auth)).status_code == 200
    too_big = {"x": "a" * (32 * 1024 - 7)}
    refused = await ext.put(SAVE, json={"version": 1, "data": too_big}, headers=auth)
    assert refused.status_code == 413 and refused.json()["detail"]
    # Counted in bytes: a kanji is three.
    assert (await ext.put(SAVE, json={"version": 1, "data": {"x": "山" * 11_000}}, headers=auth)).status_code == 413


async def test_each_app_and_account_has_its_own_save(api, ext, register, tower):
    auth, other = await register("student"), await register("student")
    await ext.put(SAVE, json={"version": 0, "data": {"mine": True}}, headers=auth)
    assert (await ext.get(SAVE, headers=other)).json()["version"] == 0
    assert (await ext.get("/apps/tower/save", headers=auth)).json()["version"] == 0


async def test_a_personal_token_saves_only_for_its_own_app(api, ext, register):
    auth = await register("student")
    own = await token(api, auth, ["practice"])
    assert (await ext.put(SAVE, json={"version": 0, "data": {"a": 1}}, headers=own)).status_code == 200
    other = await token(api, auth, ["practice"], app="tower")
    assert (await ext.get(SAVE, headers=other)).status_code == 403
    assert (await ext.put(SAVE, json={"version": 1, "data": {}}, headers=other)).status_code == 403
    reader = await token(api, auth, ["progress:read"])
    assert (await ext.get(SAVE, headers=reader)).status_code == 403


async def test_only_a_known_game_has_a_save(api, ext, register):
    """A game is known by its catalogue; any other name would make a row per name sent."""
    auth = await register("student")
    assert (await ext.put("/apps/invented/save", json={"version": 0, "data": {"a": 1}}, headers=auth)).status_code == 404
    assert (await ext.get("/apps/invented/save", headers=auth)).status_code == 404


async def test_a_save_is_an_object(api, ext, register):
    auth = await register("student")
    assert (await ext.put(SAVE, json={"version": 0, "data": [1, 2]}, headers=auth)).status_code == 422
