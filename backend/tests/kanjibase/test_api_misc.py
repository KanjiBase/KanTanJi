"""Imports, checks dashboard, autofixes, accounts and file uploads."""

from __future__ import annotations

import json

from conftest import ANON, FIXTURES, kanji_doc, seed, vocab_doc

from kanjibase.api.v1.imports import MAX_TITLE, _default_title
from kanjibase.db import session as db_session
from kanjibase.db.models import UserRole
from kanjibase.repositories import UserRepository
from kanjibase.services.auth import AuthService

REAL = (FIXTURES / "real-set-test-data.json").read_bytes()
SETS = (FIXTURES / "test-data-set.json").read_bytes()


def _files(*named):
    return [("files", (name, raw, "application/octet-stream")) for name, raw in named]


# -- imports ----------------------------------------------------------------
async def test_import_requires_an_account(client):
    response = await client.post("/imports/preview", files=_files(("real.json", REAL)), headers=ANON)
    assert response.status_code == 401


def test_default_import_title_fits_the_column():
    assert _default_title(["a", "b"]) == "Import a, b"
    many = [f"lesson-{i:03}" for i in range(100)]
    title = _default_title(many)
    assert len(title) <= MAX_TITLE and title.startswith("Import lesson-000, ") and title.endswith(" more")
    assert len(_default_title(["x" * 500])) == MAX_TITLE


async def test_import_with_a_long_sheet_name_and_title(client, contributor_headers):
    name = "x" * 300 + ".json"
    created = await client.post("/imports", files=_files((name, REAL)), headers=contributor_headers)
    assert created.status_code == 201, created.text
    assert len(created.json()["title"]) <= MAX_TITLE
    rejected = await client.post(
        "/imports", files=_files(("real.json", REAL)), data={"title": "x" * 257}, headers=contributor_headers
    )
    assert rejected.status_code == 422


async def test_import_preview_then_proposal_then_reimport(client, contributor_headers, reviewer_headers):
    preview = await client.post(
        "/imports/preview", files=_files(("real.json", REAL), ("sets.json", SETS)), headers=contributor_headers
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["stats"]["changes"]["kanji"]["create"] >= 20
    assert body["stats"]["changes"]["collection"]["create"] == 2
    # The dictionary-backed checks run on the import before anything is saved.
    rules = {f["rule"] for f in body["checks"]["introduced"]}
    assert "vocab.reading_unknown" in rules and "vocab.irregular_unlabeled" in rules

    created = await client.post(
        "/imports", files=_files(("real.json", REAL), ("sets.json", SETS)), data={"title": "Initial"}, headers=contributor_headers
    )
    assert created.status_code == 201, created.text
    proposal = created.json()
    assert proposal["source"] == "csv" and proposal["title"] == "Initial"
    merged = await client.post(f"/proposals/{proposal['id']}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text

    # Re-importing the same sheet changes nothing.
    again = await client.post("/imports/preview", files=_files(("real.json", REAL)), headers=contributor_headers)
    assert again.json()["change_total"] == 0

    # Edit the sheet: one meaning changed, one word gone.
    rows = json.loads(REAL)
    rows[0] = ["kanji", "一", "imi", "jedna, první, 1", "onyomi", "イチ", "kunyomi", "ひと・つ"]
    # The last word of 一, so the positions of the others do not shift.
    removed = rows.pop(7)
    edited = json.dumps(rows, ensure_ascii=False).encode()
    merge_mode = (await client.post("/imports/preview", files=_files(("real.json", edited)), headers=contributor_headers)).json()
    assert merge_mode["stats"]["changes"] == {"kanji": {"create": 0, "update": 1, "delete": 0}}
    mirror = (
        await client.post(
            "/imports/preview", files=_files(("real.json", edited)), data={"mode": "mirror"}, headers=contributor_headers
        )
    ).json()
    deleted = {c["entity_type"]: c for c in mirror["changes"] if c["op"] == "delete"}
    # Mirror mode removes the dropped word, and also everything that came from
    # the sets file, which was not part of this upload.
    assert removed[3] == deleted["vocab"]["before"]["tango"]
    dropped_sets = {c["before"]["legacy_id"] for c in mirror["changes"] if c["entity_type"] == "collection"}
    assert dropped_sets == {"1", "2"}


async def test_reimport_keeps_fields_the_sheet_does_not_own(client, contributor_headers, reviewer_headers):
    sheet = json.dumps([["kanji", "一", "imi", "jedna"], ["kanji", "一", "tango", "一<いち>", "imi", "jedna"]]).encode()
    created = await client.post("/imports", files=_files(("s.json", sheet)), headers=contributor_headers)
    await client.post(f"/proposals/{created.json()['id']}/merge", json={}, headers=reviewer_headers)
    detail = (await client.get("/kanji/一")).json()
    kanji, word = detail["kanji"], detail["vocab"][0]
    guid = word["data"]["anki_guid"]

    # Someone adds an English meaning and fixes the furigana in the app...
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": {**kanji["data"], "meaning": {"cs": "jedna", "en": "one"}}},
            {"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": {**word["data"], "tango": "一＜いち＞"}},
        ],
    )
    # ...and the sheet is re-imported with a new Czech meaning.
    sheet2 = json.dumps([["kanji", "一", "imi", "jedna, první"], ["kanji", "一", "tango", "一<いち>", "imi", "jedna"]]).encode()
    created = await client.post("/imports", files=_files(("s.json", sheet2)), headers=contributor_headers)
    await client.post(f"/proposals/{created.json()['id']}/merge", json={}, headers=reviewer_headers)
    detail = (await client.get("/kanji/一")).json()
    assert detail["kanji"]["data"]["meaning"] == {"cs": "jedna, první", "en": "one"}
    assert detail["vocab"][0]["data"]["anki_guid"] == guid


async def test_kana_words(client, contributor_headers, reviewer_headers):
    sheet = json.dumps(
        [
            ["kanji", "味", "imi", "chuť"],
            ["anchor", "味", "tango", "あっさり", "imi", "lehce"],
            ["tango", "しっかり", "imi", "pevně"],
        ]
    ).encode()
    created = await client.post("/imports", files=_files(("s.json", sheet)), headers=contributor_headers)
    merged = await client.post(f"/proposals/{created.json()['id']}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text

    words = (await client.get("/kana")).json()
    assert {(w["data"]["tango"], w["data"]["anchor"]) for w in words} == {("あっさり", "味"), ("しっかり", None)}
    detail = (await client.get("/kanji/味")).json()
    assert [w["data"]["tango"] for w in detail["vocab"]] == ["あっさり"]


async def test_import_reports_row_problems(client, contributor_headers):
    sheet = b"kanji,\xe4\xb8\x80,imi\nkanji,\xe4\xb8\x80,imi,jedna\n"
    body = (await client.post("/imports/preview", files=_files(("bad.csv", sheet)), headers=contributor_headers)).json()
    assert body["issues"][0]["row"] == 1 and "has no value" in body["issues"][0]["message"]


# -- checks -----------------------------------------------------------------
async def test_health_autofix_and_suppression(client, reviewer_headers):
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc(meaning="Jedna ")},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc(tango="一<ひと>つ", meaning="Tokio")},
        ],
    )
    health = (await client.get("/checks/health")).json()
    capital = [f for f in health["findings"] if f["rule"] == "text.capitalized"]
    spaces = [f for f in health["findings"] if f["rule"] == "text.whitespace"]
    assert len(capital) == 2 and len(spaces) == 1

    jedna = next(f for f in capital if "Jedna" in f["message"])
    tokio = next(f for f in capital if "Tokio" in f["message"])

    # A proper noun: a reviewer silences it.
    assert (await client.post("/checks/suppressions", json={"finding_id": tokio["id"]}, headers=ANON)).status_code == 401
    r = await client.post("/checks/suppressions", json={"finding_id": tokio["id"], "reason": "city"}, headers=reviewer_headers)
    assert r.status_code == 204
    health = (await client.get("/checks/health")).json()
    assert health["suppressed"] == 1

    # Two fixes on one word compose into a single change.
    fix = await client.post("/checks/fixes", json={"finding_ids": [jedna["id"], spaces[0]["id"]]}, headers=ANON)
    assert fix.status_code == 201, fix.text
    proposal = fix.json()
    assert proposal["source"] == "autofix" and proposal["counts"]["update"] == 1
    await client.post(f"/proposals/{proposal['id']}/merge", json={}, headers=reviewer_headers)
    words = (await client.get("/kanji/一")).json()["vocab"]
    assert {w["data"]["meaning"]["cs"] for w in words} == {"jedna", "Tokio"}
    assert not [f for f in (await client.get("/checks/health")).json()["findings"] if f["rule"].startswith("text.")]


async def test_preview_gives_live_feedback(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    out = await client.post(
        "/checks/preview",
        json={
            "changes": [
                {"op": "create", "entity_type": "vocab", "entity_id": "w1", "data": vocab_doc(tango="一<いち", meaning="Jedna")},
                {"op": "create", "entity_type": "vocab", "entity_id": "w2", "data": vocab_doc(tango="一<ひと>つ", meaning="Jeden")},
            ]
        },
    )
    assert out.status_code == 200
    rules = {f["rule"] for f in out.json()["introduced"]}
    assert {"furigana.syntax", "text.capitalized"} <= rules


async def test_entities_by_ids_for_editing_findings(client, reviewer_headers):
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc()},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc()},
        ],
    )
    dup = next(f for f in (await client.get("/checks/health")).json()["findings"] if f["rule"] == "vocab.duplicate")
    kanji_id = (await client.get("/kanji/一")).json()["kanji"]["id"]
    ids = [dup["entity_id"], *dup["related"], kanji_id, "missing", dup["entity_id"]]
    out = await client.get("/entities", params={"ids": ids})
    assert out.status_code == 200, out.text
    items = out.json()["items"]
    # Requested order, duplicates and unknown ids dropped, any entity type.
    assert [i["id"] for i in items] == [dup["entity_id"], *dup["related"], kanji_id]
    assert {i["type"] for i in items} == {"vocab", "kanji"}
    assert all(i["proposal"] is None for i in items)

    pending = await client.post(
        "/proposals",
        json={"title": "drop", "changes": [{"op": "delete", "entity_type": "vocab", "entity_id": dup["entity_id"]}]},
        headers=reviewer_headers,
    )
    marked = (await client.get("/entities", params={"ids": [dup["entity_id"]]})).json()["items"]
    assert marked[0]["proposal"] == pending.json()["id"]


async def test_rules_listing(client):
    rules = (await client.get("/checks/rules")).json()
    assert any(r["code"] == "vocab.duplicate_meaning" for r in rules)


async def test_reference_endpoints(client):
    word = (await client.get("/reference/word", params={"surface": "大人"})).json()
    adult = next(r for r in word["readings"] if r["reading"] == "おとな")
    assert adult["irregular"] is True and adult["furigana"] == "<大人><おとな>"
    kanji = (await client.get("/reference/kanji/水")).json()
    assert kanji["radical"]["number"] == 85 and kanji["radical"]["meaning"]["cs"]
    parsed = (await client.post("/furigana/parse", json={"text": "大<だい>学<がく>"})).json()
    assert parsed["reading"] == "だいがく" and not parsed["errors"]


# -- accounts ---------------------------------------------------------------
async def test_register_login_and_roles(client, admin_headers):
    registered = await client.post("/auth/register", json={"username": "mia", "password": "longpassword"})
    assert registered.status_code == 201
    assert registered.json()["user"]["role"] == "contributor"
    assert (await client.post("/auth/login", json={"username": "MIA", "password": "nope-nope"})).status_code == 403
    token = (await client.post("/auth/login", json={"username": "MIA", "password": "longpassword"})).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.get("/auth/me", headers=headers)).json()["username"] == "mia"
    assert (await client.get("/users", headers=headers)).status_code == 403

    users = (await client.get("/users", headers=admin_headers)).json()
    mia = next(u for u in users if u["username"] == "mia")
    promoted = await client.patch(f"/users/{mia['id']}", json={"role": "reviewer"}, headers=admin_headers)
    assert promoted.json()["role"] == "reviewer"


async def test_change_own_password(client):
    token = (await client.post("/auth/register", json={"username": "ken", "password": "first-password"})).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    wrong = await client.post("/auth/password", json={"current_password": "nope", "new_password": "second-password"}, headers=headers)
    assert wrong.status_code == 403
    short = await client.post("/auth/password", json={"current_password": "first-password", "new_password": "short"}, headers=headers)
    assert short.status_code == 422
    ok = await client.post("/auth/password", json={"current_password": "first-password", "new_password": "second-password"}, headers=headers)
    assert ok.status_code == 204
    assert (await client.post("/auth/login", json={"username": "ken", "password": "first-password"})).status_code == 403
    assert (await client.post("/auth/login", json={"username": "ken", "password": "second-password"})).status_code == 200
    assert (await client.post("/auth/password", json={"current_password": "x", "new_password": "second-password"})).status_code == 401


async def test_admin_resets_a_password(client, admin_headers):
    ken = (await client.post("/auth/register", json={"username": "ken", "password": "first-password"})).json()["user"]
    reset = await client.patch(f"/users/{ken['id']}", json={"password": "reset-by-admin"}, headers=admin_headers)
    assert reset.status_code == 200
    assert (await client.post("/auth/login", json={"username": "ken", "password": "reset-by-admin"})).status_code == 200


async def test_bootstrap_admin_from_env(settings):
    """Like Keycloak: created once from env, a later password change survives restarts."""
    from kanjibase.core.security import verify_password

    settings = settings.model_copy(update={"admin_username": "boss", "admin_password": "from-the-env"})
    async with db_session.session_scope() as session:
        auth = AuthService(UserRepository(session), settings)
        boss = await auth.ensure_admin()
        assert boss is not None and boss.role == UserRole.admin
        await auth.change_password(boss, "from-the-env", "changed-in-ui")
    async with db_session.session_scope() as session:
        assert await AuthService(UserRepository(session), settings).ensure_admin() is None
        boss = await UserRepository(session).by_username("boss")
        assert verify_password("changed-in-ui", boss.password_hash)
    no_password = settings.model_copy(update={"admin_username": "other", "admin_password": ""})
    async with db_session.session_scope() as session:
        assert await AuthService(UserRepository(session), no_password).ensure_admin() is None


# -- files ------------------------------------------------------------------
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


async def test_upload_and_serve_file(client):
    uploaded = await client.post("/files", files={"file": ("stroke.png", PNG, "text/plain")})
    assert uploaded.status_code == 201
    body = uploaded.json()
    assert body["mime"] == "image/png" and body["size"] == len(PNG)
    served = await client.get(f"/files/{body['file']}")
    assert served.status_code == 200 and served.content == PNG
    assert served.headers["content-type"] == "image/png"
    assert "sandbox" in served.headers["content-security-policy"]


async def test_upload_rejects_unknown_types(client):
    out = await client.post("/files", files={"file": ("x.exe", b"MZ\x90\x00", "image/png")})
    assert out.status_code == 422


async def test_asset_attached_through_a_proposal(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc()}])
    kanji_id = (await client.get("/kanji/一")).json()["kanji"]["id"]
    file = (await client.post("/files", files={"file": ("s.png", PNG, "image/png")})).json()
    asset = {
        "title": "Stroke order of 一",
        "description": "hand drawn",
        "file": file["file"],
        "mime": file["mime"],
        "size": file["size"],
        "links": [{"entity_type": "kanji", "entity_id": kanji_id, "role": "stroke-order"}],
    }
    proposal = await client.post("/proposals", json={"changes": [{"op": "create", "entity_type": "asset", "data": asset}]}, headers=ANON)
    assert proposal.status_code == 201
    detail = (await client.get(f"/proposals/{proposal.json()['id']}")).json()
    assert any(f["rule"] == "asset.license_unknown" for f in detail["checks"]["introduced"])
    await client.post(f"/proposals/{proposal.json()['id']}/merge", json={}, headers=reviewer_headers)
    assets = (await client.get("/entities", params={"type": "asset"})).json()
    assert assets["items"][0]["data"]["license"] == "unknown"
