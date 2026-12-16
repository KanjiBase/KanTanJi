"""Accounts: sign-in, registration, password change, user administration."""

from __future__ import annotations

from contract.helpers import assert_each, assert_error, assert_shape

USER = {"id": str, "username": str, "display_name": str, "email": (str, type(None)), "role": str, "active": bool}
TOKEN = {"access_token": str, "token_type": str, "user": USER}


async def test_register_signs_the_new_contributor_in(client):
    response = await client.post(
        "/auth/register", json={"username": "hana", "password": "password123", "display_name": "Hana", "email": "h@example.org"}
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert_shape(body, TOKEN)
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "contributor" and body["user"]["display_name"] == "Hana"

    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200 and me.json() == body["user"]


async def test_register_validates_and_refuses_taken_names(client):
    assert_error(await client.post("/auth/register", json={"username": "ab", "password": "password123"}), 422)
    assert_error(await client.post("/auth/register", json={"username": "hana", "password": "short"}), 422)
    await client.post("/auth/register", json={"username": "hana", "password": "password123"})
    again = await client.post("/auth/register", json={"username": "hana", "password": "password123"})
    assert again.status_code in (409, 422), again.text


async def test_login(client, admin_headers):
    ok = await client.post("/auth/login", json={"username": "admin", "password": "password123"})
    assert ok.status_code == 200, ok.text
    assert_shape(ok.json(), TOKEN)
    assert ok.json()["user"]["role"] == "admin"

    assert_error(await client.post("/auth/login", json={"username": "admin", "password": "wrong-password"}), 403)
    assert_error(await client.post("/auth/login", json={"username": "nobody", "password": "password123"}), 403)


async def test_me_needs_a_valid_token(client):
    assert_error(await client.get("/auth/me"), 401)
    assert (await client.get("/auth/me", headers={"Authorization": "Bearer not-a-token"})).status_code == 401


async def test_change_password(client, contributor_headers):
    wrong = await client.post(
        "/auth/password", json={"current_password": "nope-nope", "new_password": "brand-new-pass"}, headers=contributor_headers
    )
    assert_error(wrong, 403)
    changed = await client.post(
        "/auth/password", json={"current_password": "password123", "new_password": "brand-new-pass"}, headers=contributor_headers
    )
    assert changed.status_code == 204, changed.text
    assert (await client.post("/auth/login", json={"username": "contrib", "password": "password123"})).status_code == 403
    assert (await client.post("/auth/login", json={"username": "contrib", "password": "brand-new-pass"})).status_code == 200


async def test_admin_creates_lists_and_updates_users(client, admin_headers):
    created = await client.post(
        "/users", json={"username": "rita", "password": "password123", "role": "reviewer"}, headers=admin_headers
    )
    assert created.status_code == 201, created.text
    rita = created.json()
    assert_shape(rita, USER)
    assert rita["role"] == "reviewer" and rita["active"] is True

    listed = (await client.get("/users", headers=admin_headers)).json()
    assert_each(listed, USER)
    assert {u["username"] for u in listed} >= {"admin", "rita"}

    duplicate = await client.post("/users", json={"username": "rita", "password": "password123"}, headers=admin_headers)
    assert duplicate.status_code in (409, 422), duplicate.text

    patched = await client.patch(
        f"/users/{rita['id']}", json={"role": "contributor", "display_name": "Rita K."}, headers=admin_headers
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["role"] == "contributor" and patched.json()["display_name"] == "Rita K."

    deactivated = await client.patch(f"/users/{rita['id']}", json={"active": False}, headers=admin_headers)
    assert deactivated.json()["active"] is False
    assert (await client.post("/auth/login", json={"username": "rita", "password": "password123"})).status_code == 403

    assert_error(await client.patch("/users/no-such-user", json={"active": False}, headers=admin_headers), 404)


async def test_admin_cannot_demote_or_deactivate_themselves(client, admin_headers):
    me = (await client.get("/auth/me", headers=admin_headers)).json()
    assert_error(await client.patch(f"/users/{me['id']}", json={"role": "reviewer"}, headers=admin_headers), 403)
    assert_error(await client.patch(f"/users/{me['id']}", json={"active": False}, headers=admin_headers), 403)


async def test_admin_password_reset(client, admin_headers, contributor_headers):
    contributor = (await client.get("/auth/me", headers=contributor_headers)).json()
    reset = await client.patch(f"/users/{contributor['id']}", json={"password": "reset-by-admin"}, headers=admin_headers)
    assert reset.status_code == 200, reset.text
    assert (await client.post("/auth/login", json={"username": "contrib", "password": "reset-by-admin"})).status_code == 200
