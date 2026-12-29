"""Connecting an outside game by device code: it never sees the password."""

from __future__ import annotations

import asyncio
import re
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text, update

from app.db import models
from app.db.session import session_scope

GAME = {"app": "yashiro", "name": "Yashiro on Pixel 7", "scopes": ["practice", "progress:read", "spend"]}
PASSWORD = "password123"


async def ask_code(ext, **fields) -> dict:
    response = await ext.post("/connect", json={**GAME, **fields})
    assert response.status_code == 201, response.text
    return response.json()


async def poll(ext, code: dict):
    return await ext.post("/connect/poll", json={"device_code": code["device_code"]})


async def approve(api, auth, user_code: str, *, password=PASSWORD, scopes=None):
    return await api.post(
        f"/tokens/connect/{user_code}", json={"password": password, "scopes": scopes or GAME["scopes"]}, headers=auth
    )


async def wait_a_poll(code: dict) -> None:
    """As if the game had waited its interval since it last polled."""
    async with session_scope() as db:
        await db.execute(
            update(models.ConnectRequest)
            .where(models.ConnectRequest.user_code == code["user_code"].replace("-", ""))
            .values(last_polled_at=datetime.now(timezone.utc) - timedelta(seconds=10))
        )
        await db.commit()


async def test_a_game_gets_its_token_once_the_learner_approves(api, ext, register):
    auth = await register("student")
    code = await ask_code(ext)
    assert re.fullmatch(r"[A-HJKMNP-Z2-9]{4}-[A-HJKMNP-Z2-9]{4}", code["user_code"])
    assert code["expires_in"] == 600 and code["interval"] == 5
    assert (await poll(ext, code)).json() == {"status": "pending"}

    typed = code["user_code"].replace("-", "").lower()
    shown = await api.get(f"/tokens/connect/{typed}", headers=auth)
    assert shown.status_code == 200, shown.text
    assert {key: shown.json()[key] for key in ("app", "name", "scopes")} == GAME

    approved = await approve(api, auth, typed, scopes=["practice", "spend"])
    assert approved.status_code == 204, approved.text
    await wait_a_poll(code)
    collected = await poll(ext, code)
    assert collected.status_code == 200, collected.text
    body = collected.json()
    assert body["status"] == "approved" and body["app"] == "yashiro" and body["scopes"] == ["practice", "spend"]

    as_game = {"Authorization": f"Bearer {body['token']}"}
    me = (await ext.get("/me", headers=as_game)).json()
    assert me["app"] == "yashiro" and me["scopes"] == ["practice", "spend"]
    listed = (await api.get("/tokens", headers=auth)).json()["tokens"]
    assert [(token["name"], token["app"]) for token in listed] == [(GAME["name"], "yashiro")]

    await wait_a_poll(code)
    again = await poll(ext, code)
    assert again.status_code == 410 and "token" not in again.json()
    assert again.json()["reason"] == "collected" and again.json()["detail"]


async def test_only_a_hash_of_the_device_code_is_kept(api, ext):
    code = await ask_code(ext)
    async with session_scope() as db:
        row = await db.scalar(
            select(models.ConnectRequest).where(models.ConnectRequest.user_code == code["user_code"].replace("-", ""))
        )
    assert row is not None and code["device_code"] not in str(vars(row))


async def test_polling_faster_than_the_interval_waits(api, ext):
    code = await ask_code(ext)
    assert (await poll(ext, code)).status_code == 200
    fast = await poll(ext, code)
    assert fast.status_code == 429 and fast.headers["Retry-After"] == "5"
    await wait_a_poll(code)
    assert (await poll(ext, code)).json() == {"status": "pending"}


async def test_a_wrong_password_approves_nothing(api, ext, register):
    auth = await register("student")
    code = await ask_code(ext)
    refused = await approve(api, auth, code["user_code"], password="not-it")
    assert refused.status_code == 403
    assert (await api.get("/tokens", headers=auth)).json()["tokens"] == []
    assert (await poll(ext, code)).json() == {"status": "pending"}
    assert (await approve(api, auth, code["user_code"])).status_code == 204


async def test_approving_may_drop_scopes_but_never_add_one(api, ext, register):
    auth = await register("student")
    code = await ask_code(ext, scopes=["practice"])
    wider = await approve(api, auth, code["user_code"], scopes=["practice", "spend"])
    assert wider.status_code == 422
    assert (await approve(api, auth, code["user_code"], scopes=[])).status_code == 422
    assert (await api.get("/tokens", headers=auth)).json()["tokens"] == []


async def test_a_denied_code_gives_nothing(api, ext, register):
    auth = await register("student")
    code = await ask_code(ext)
    assert (await api.delete(f"/tokens/connect/{code['user_code']}", headers=auth)).status_code == 204
    denied = await poll(ext, code)
    assert denied.status_code == 410 and denied.json()["reason"] == "denied"
    assert (await approve(api, auth, code["user_code"])).status_code == 410
    assert (await api.get(f"/tokens/connect/{code['user_code']}", headers=auth)).status_code == 410


async def test_an_expired_code_gives_nothing(api, ext, register):
    auth = await register("student")
    code = await ask_code(ext)
    async with session_scope() as db:
        await db.execute(
            update(models.ConnectRequest)
            .where(models.ConnectRequest.user_code == code["user_code"].replace("-", ""))
            .values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        )
        await db.commit()
    expired = await poll(ext, code)
    assert expired.status_code == 410 and expired.json()["reason"] == "expired"
    assert (await api.get(f"/tokens/connect/{code['user_code']}", headers=auth)).status_code == 410
    assert (await approve(api, auth, code["user_code"])).status_code == 410


async def test_a_code_is_approved_once(api, ext, register):
    auth, other = await register("student"), await register("student")
    code = await ask_code(ext)
    assert (await approve(api, auth, code["user_code"])).status_code == 204
    assert (await approve(api, other, code["user_code"])).status_code == 410
    assert (await api.get("/tokens", headers=other)).json()["tokens"] == []
    assert len((await api.get("/tokens", headers=auth)).json()["tokens"]) == 1


async def test_a_token_revoked_before_it_is_collected_is_not_handed_out(api, ext, register):
    auth = await register("student")
    code = await ask_code(ext)
    await approve(api, auth, code["user_code"])
    [token] = (await api.get("/tokens", headers=auth)).json()["tokens"]
    await api.delete(f"/tokens/{token['id']}", headers=auth)
    revoked = await poll(ext, code)
    assert revoked.status_code == 410 and revoked.json()["reason"] == "denied"


@pytest.mark.parametrize("typed", ["ABCD-EFGH", "0000-0000", "short", "ABCD-EFGH-JKMN"])
async def test_an_unknown_code_is_not_found(api, ext, register, typed):
    auth = await register("student")
    assert (await api.get(f"/tokens/connect/{typed}", headers=auth)).status_code == 404
    assert (await approve(api, auth, typed)).status_code == 404
    assert (await ext.post("/connect/poll", json={"device_code": "nothing"})).status_code == 404


async def test_approving_needs_the_apps_own_sign_in(api, ext, register):
    auth = await register("student")
    secret = (await api.post(
        "/tokens", json={"name": "Old", "app": "old", "scopes": ["practice"], "password": PASSWORD}, headers=auth
    )).json()["secret"]
    code = await ask_code(ext)
    as_token = {"Authorization": f"Bearer {secret}"}
    assert (await api.get(f"/tokens/connect/{code['user_code']}", headers=as_token)).status_code == 401
    assert (await approve(api, as_token, code["user_code"])).status_code == 401
    assert (await api.get(f"/tokens/connect/{code['user_code']}")).status_code == 401


@pytest.mark.parametrize(
    "fields",
    [{"app": "Yashiro"}, {"app": "1game"}, {"app": "y"}, {"name": ""}, {"name": "x" * 61}, {"name": "   "},
     {"scopes": []}, {"scopes": ["admin"]}],
)
async def test_a_game_must_say_who_it_is(api, ext, fields):
    assert (await ext.post("/connect", json={**GAME, **fields})).status_code == 422


async def test_an_address_asks_for_ten_codes_a_minute(api, ext):
    statuses = [(await ext.post("/connect", json=GAME)).status_code for _ in range(11)]
    assert statuses == [201] * 10 + [429]


async def waiting_on_a_lock() -> None:
    """Until a statement about tokens or connect requests waits for a lock."""
    for _ in range(200):
        async with session_scope() as db:
            waiting = await db.scalar(
                text(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
                    " AND wait_event_type = 'Lock'"
                    " AND (query ILIKE '%personal_tokens%' OR query ILIKE '%connect_requests%')"
                )
            )
        if waiting:
            return
        await asyncio.sleep(0.05)
    raise AssertionError("nothing waited for a lock")


async def test_revoking_takes_the_connect_request_before_the_token(api, ext, register):
    """A poll locks the request, then rewrites the token's key. Revoking the
    token must queue for the request first too: holding the token while it
    waits for the request (to clear its token_id) deadlocks against the poll."""
    auth = await register("student")
    code = await ask_code(ext)
    await approve(api, auth, code["user_code"])
    [listed] = (await api.get("/tokens", headers=auth)).json()["tokens"]
    token_id = uuid.UUID(listed["id"])

    async with session_scope() as polling:
        await polling.execute(
            select(models.ConnectRequest.id).where(models.ConnectRequest.token_id == token_id).with_for_update()
        )
        revoking = asyncio.create_task(api.delete(f"/tokens/{token_id}", headers=auth))
        await waiting_on_a_lock()
        async with session_scope() as other:
            free = await other.scalar(
                select(models.PersonalToken.id).where(models.PersonalToken.id == token_id).with_for_update(nowait=True)
            )
            assert free == token_id
            await other.rollback()
    assert (await revoking).status_code == 204


async def expire(code: dict) -> None:
    async with session_scope() as db:
        await db.execute(
            update(models.ConnectRequest)
            .where(models.ConnectRequest.user_code == code["user_code"].replace("-", ""))
            .values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        )
        await db.commit()


async def test_a_token_never_collected_goes_when_its_code_expires(api, ext, register):
    """Its key was never shown to anyone, so nobody can ever use it."""
    auth = await register("student")
    code = await ask_code(ext)
    await approve(api, auth, code["user_code"])
    await expire(code)
    late = await poll(ext, code)
    assert late.status_code == 410 and late.json()["reason"] == "expired"
    assert (await api.get("/tokens", headers=auth)).json()["tokens"] == []


async def test_a_token_never_collected_nor_polled_for_goes_too(api, ext, register):
    auth = await register("student")
    code = await ask_code(ext)
    await approve(api, auth, code["user_code"])
    await expire(code)
    await ask_code(ext)
    assert (await api.get("/tokens", headers=auth)).json()["tokens"] == []
