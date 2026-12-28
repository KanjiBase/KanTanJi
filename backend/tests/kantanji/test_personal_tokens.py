"""Personal tokens: keys outside apps act for their owner with, on the external API only."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update

from app.db import models
from app.db.session import session_scope
from app.repositories.personal_token_repository import PersonalTokenRepository
from app.repositories.user_repository import UserRepository
from app.services.personal_tokens import MAX_TOKENS, PersonalTokens

GAME = {
    "name": "Tower on my laptop", "app": "tower", "scopes": ["practice", "progress:read"], "password": "password123"
}


async def holder(secret: str):
    async with session_scope() as session:
        found = await PersonalTokens(PersonalTokenRepository(session), UserRepository(session)).holder(secret)
        await session.commit()
        return found


async def test_the_key_is_shown_once_and_acts_for_its_owner(api, register):
    owner = await register("student")
    made = await api.post("/tokens", json=GAME, headers=owner)
    assert made.status_code == 201, made.text
    secret = made.json()["secret"]
    assert secret.startswith("ktj_")

    listed = (await api.get("/tokens", headers=owner)).json()["tokens"]
    assert [token["id"] for token in listed] == [made.json()["token"]["id"]]
    assert secret not in str(listed)

    me = (await api.get("/auth/me", headers=owner)).json()
    found = await holder(secret)
    assert found is not None and found.user.id == me["id"]
    assert found.token.scopes == ["practice", "progress:read"]


async def test_a_personal_token_does_not_open_the_app_api(api, register):
    owner = await register("student")
    secret = (await api.post("/tokens", json=GAME, headers=owner)).json()["secret"]
    for path in ("/auth/me", "/tokens", "/favourites"):
        response = await api.get(path, headers={"Authorization": f"Bearer {secret}"})
        assert response.status_code == 401, path


async def test_a_token_cannot_make_another(api, register):
    owner = await register("student")
    secret = (await api.post("/tokens", json=GAME, headers=owner)).json()["secret"]
    response = await api.post("/tokens", json=GAME, headers={"Authorization": f"Bearer {secret}"})
    assert response.status_code == 401


async def test_a_revoked_token_stops_working(api, register):
    owner = await register("student")
    made = (await api.post("/tokens", json=GAME, headers=owner)).json()
    gone = await api.delete(f"/tokens/{made['token']['id']}", headers=owner)
    assert gone.status_code == 204
    assert (await api.get("/tokens", headers=owner)).json()["tokens"] == []
    assert await holder(made["secret"]) is None
    assert (await api.delete(f"/tokens/{made['token']['id']}", headers=owner)).status_code == 404


async def test_an_expired_token_stops_working(api, register):
    owner = await register("student")
    made = (await api.post("/tokens", json={**GAME, "days": 30}, headers=owner)).json()
    assert await holder(made["secret"]) is not None
    async with session_scope() as session:
        await session.execute(
            update(models.PersonalToken)
            .where(models.PersonalToken.id == uuid.UUID(made["token"]["id"]))
            .values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        )
        await session.commit()
    assert await holder(made["secret"]) is None


async def test_a_made_up_key_acts_for_nobody(api):
    assert await holder("ktj_" + "a" * 43) is None
    assert await holder("not-a-token") is None


async def test_nobody_revokes_another_accounts_token(api, register):
    owner, other = await register("student"), await register("student")
    made = (await api.post("/tokens", json=GAME, headers=owner)).json()
    assert (await api.delete(f"/tokens/{made['token']['id']}", headers=other)).status_code == 404
    assert await holder(made["secret"]) is not None


@pytest.mark.parametrize(
    "change",
    [{"app": "Tower Game"}, {"app": ""}, {"name": "  "}, {"scopes": []}, {"days": 0}, {"days": 366}],
    ids=["app with spaces", "no app", "blank name", "no scope", "zero days", "over a year"],
)
async def test_a_token_needs_a_name_an_app_and_a_permission(api, register, change):
    owner = await register("student")
    response = await api.post("/tokens", json={**GAME, **change}, headers=owner)
    assert response.status_code == 422, response.text


async def test_an_account_holds_a_bounded_number_of_tokens(api, register):
    owner = await register("student")
    for _ in range(MAX_TOKENS):
        assert (await api.post("/tokens", json=GAME, headers=owner)).status_code == 201
    assert (await api.post("/tokens", json=GAME, headers=owner)).status_code == 422


async def test_guests_have_no_tokens(api):
    assert (await api.get("/tokens")).status_code == 401


async def test_a_new_password_revokes_every_token(api, register):
    owner = await register("student")
    secret = (await api.post("/tokens", json=GAME, headers=owner)).json()["secret"]
    changed = await api.post(
        "/auth/password", json={"current_password": "password123", "new_password": "password456"}, headers=owner
    )
    assert changed.status_code == 200, changed.text
    assert await holder(secret) is None
    fresh = {"Authorization": f"Bearer {changed.json()['access_token']}"}
    assert (await api.get("/tokens", headers=fresh)).json()["tokens"] == []


async def test_tokens_made_at_once_still_stop_at_the_limit(api, register):
    import asyncio

    owner = await register("student")
    made = await asyncio.gather(*(api.post("/tokens", json=GAME, headers=owner) for _ in range(MAX_TOKENS + 5)))
    assert sum(response.status_code == 201 for response in made) == MAX_TOKENS
    assert len((await api.get("/tokens", headers=owner)).json()["tokens"]) == MAX_TOKENS


async def test_making_a_token_takes_the_password(api, register):
    owner = await register("student")
    response = await api.post("/tokens", json={**GAME, "password": "not-mine"}, headers=owner)
    assert response.status_code == 403
    assert (await api.get("/tokens", headers=owner)).json()["tokens"] == []


async def test_a_session_from_before_the_new_password_mints_no_token(api, register):
    stolen = await register("student")
    changed = await api.post(
        "/auth/password", json={"current_password": "password123", "new_password": "password456"}, headers=stolen
    )
    assert changed.status_code == 200
    assert (await api.post("/tokens", json=GAME, headers=stolen)).status_code == 403
