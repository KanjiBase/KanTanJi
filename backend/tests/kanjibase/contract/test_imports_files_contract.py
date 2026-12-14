"""Sheet imports, uploaded files, the service health probe and public downloads."""

from __future__ import annotations

from conftest import FIXTURES

from contract.conftest import Course
from contract.helpers import ANY, assert_each, assert_error, assert_shape

SHEET = (FIXTURES / "real-set-test-data.json").read_bytes()
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
DOWNLOADS = "http://test/data"


def upload(name: str = "real.json", raw: bytes = SHEET) -> list:
    return [("files", (name, raw, "application/octet-stream"))]


# -- imports -------------------------------------------------------------------
async def test_import_preview(client, contributor_headers):
    preview = await client.post("/imports/preview", files=upload(), headers=contributor_headers)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert_shape(body, {"stats": dict, "issues": list, "changes": list, "change_total": int, "checks": ANY})
    assert body["change_total"] > 0
    assert_each(body["changes"], {"op": str, "entity_type": str, "key": str, "before": ANY, "after": ANY})
    assert {c["op"] for c in body["changes"]} == {"create"}
    # Previewing proposes nothing.
    assert (await client.get("/proposals")).json()["total"] == 0


async def test_import_creates_a_csv_proposal(client, contributor_headers, reviewer_headers):
    created = await client.post("/imports", files=upload(), data={"title": "From the sheet"}, headers=contributor_headers)
    assert created.status_code == 201, created.text
    proposal = created.json()
    assert proposal["source"] == "csv" and proposal["title"] == "From the sheet" and proposal["status"] == "open"

    merged = await client.post(f"/proposals/{proposal['id']}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text
    # The same sheet again has nothing left to propose.
    assert_error(await client.post("/imports", files=upload(), headers=contributor_headers), 422)
    again = (await client.post("/imports/preview", files=upload(), headers=contributor_headers)).json()
    assert again["change_total"] == 0


async def test_import_mirror_mode_and_bad_input(client, contributor_headers):
    mirror = await client.post("/imports/preview", files=upload(), data={"mode": "mirror"}, headers=contributor_headers)
    assert mirror.status_code == 200, mirror.text
    assert_error(await client.post("/imports/preview", files=upload(), data={"mode": "replace"}, headers=contributor_headers), 422)
    assert_error(await client.post("/imports/preview", files=upload("x.json", b"{not json"), headers=contributor_headers), 422)
    assert_error(await client.post("/imports", files=upload(), data={"title": "x" * 257}, headers=contributor_headers), 422)


# -- files ---------------------------------------------------------------------
async def test_file_upload_and_download(client):
    uploaded = await client.post("/files", files={"file": ("s.png", PNG, "image/png")})
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    assert_shape(body, {"file": str, "mime": str, "size": int})
    assert body["mime"] == "image/png" and body["size"] == len(PNG)

    served = await client.get(f"/files/{body['file']}")
    assert served.status_code == 200 and served.content == PNG
    assert served.headers["content-type"] == "image/png"

    same = (await client.post("/files", files={"file": ("other-name.png", PNG, "image/png")})).json()
    assert same["file"] == body["file"], "files are stored by content"


async def test_file_errors(client):
    assert_error(await client.post("/files", files={"file": ("e.png", b"", "image/png")}), 422)
    assert_error(await client.post("/files", files={"file": ("x.exe", b"MZ\x90\x00", "image/png")}), 422)
    assert_error(await client.get("/files/" + "0" * 64), 404)


# -- service health ------------------------------------------------------------
async def test_health(client):
    health = await client.get("/health")
    assert health.status_code == 200, health.text
    assert_shape(health.json(), {"status": str, "service": str, "version": str})
    assert health.json()["status"] == "ok"


# -- public downloads ------------------------------------------------------------
async def test_downloads_before_anything_is_published(client, course: Course):
    for url in (f"{DOWNLOADS}/cs/japonsky-kurz", f"{DOWNLOADS}/cs/japonsky-kurz/json"):
        for method in ("GET", "HEAD"):
            response = await client.request(method, url)
            assert response.status_code == 503, (method, url, response.status_code)
            assert int(response.headers["retry-after"]) > 0


async def test_publishing_status(client, course: Course, reviewer_headers):
    public = (await client.get("/publishing")).json()
    assert_shape(public, {"enabled": bool, "release": ANY, "revision_id": ANY, "current": ANY, "build": ANY})
    assert public["enabled"] is False and public["release"] == "2026.12"
    # Building is switched off in the test settings.
    refused = await client.post("/publishing/build", json={}, headers=reviewer_headers)
    assert_error(refused, 409)
