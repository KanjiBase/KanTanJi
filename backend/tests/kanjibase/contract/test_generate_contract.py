"""Study packs on demand, the public catalogue, and the data export."""

from __future__ import annotations

import json

from conftest import ANON

from contract.conftest import Course
from contract.helpers import ANY, assert_each, assert_error, assert_shape

JOB = {
    "id": str,
    "format": str,
    "status": str,
    "revision_id": ANY,
    "error": ANY,
    "name": ANY,
    "info": dict,
    "download": ANY,
    "created_at": str,
    "finished_at": ANY,
}


def pack(course: Course, fmt: str = "json", **options) -> dict:
    return {"options": {"format": fmt, "selection": {"collection_id": course.collection_id}, **options}}


async def test_formats(client):
    body = (await client.get("/generate/formats")).json()
    assert_shape(body, {"formats": list, "options_schema": dict})
    assert_each(body["formats"], {"format": str, "title": str, "description": str})
    assert {f["format"] for f in body["formats"]} == {"anki", "pdf", "html", "json", "lively"}
    assert "properties" in body["options_schema"]


async def test_preview(client, course: Course):
    preview = await client.post("/generate/preview", json=pack(course), headers=ANON)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert_shape(
        body,
        {
            "title": str,
            "revision_id": int,
            "kanji": list,
            "kanji_count": int,
            "word_count": int,
            "card_count": int,
            "missing": list,
            "max_kanji": ANY,
            "by_significance": dict,
        },
    )
    # The hidden lesson is not part of the course's material.
    assert body["kanji"] == ["一", "二", "三"] and body["word_count"] == 5

    lessons = (await client.post("/generate/preview", json=pack(course, selection={"collection_id": course.collection_id, "lesson_keys": ["2"]}))).json()
    assert lessons["kanji"] == ["三"]
    hand_picked = (await client.post("/generate/preview", json={"options": {"format": "anki", "selection": {"kanji": ["二", "九"]}}})).json()
    assert hand_picked["kanji"] == ["二"] and hand_picked["missing"] == ["九"] and hand_picked["card_count"] > 0

    assert_error(await client.post("/generate/preview", json={"options": {"format": "nonsense"}}), 422)


async def test_generate_job_and_download(client, course: Course):
    queued = await client.post("/generate", json=pack(course, "html"), headers=ANON)
    assert queued.status_code == 202, queued.text
    assert_shape(queued.json(), JOB)

    job = (await client.get(f"/jobs/{queued.json()['id']}")).json()
    assert_shape(job, JOB)
    assert job["status"] == "done", job
    assert job["format"] == "html" and job["download"].endswith(f"/jobs/{job['id']}/download")

    file = await client.get(f"/jobs/{job['id']}/download")
    assert file.status_code == 200
    assert file.headers["content-type"].startswith("text/html")
    assert "attachment" in file.headers.get("content-disposition", "")
    assert "一" in file.text


async def test_generate_json_pack(client, course: Course):
    queued = (await client.post("/generate", json=pack(course), headers=ANON)).json()
    file = await client.get(f"/jobs/{queued['id']}/download")
    assert file.status_code == 200
    assert isinstance(json.loads(file.content), (list, dict))


async def test_generate_from_a_release(client, course: Course):
    queued = await client.post("/generate", json={**pack(course), "release": "2026.12"}, headers=ANON)
    assert queued.status_code == 202, queued.text
    assert queued.json()["revision_id"] == course.revision_id
    assert_error(await client.post("/generate", json={**pack(course), "release": "1999.01"}, headers=ANON), 404)


async def test_unknown_jobs(client):
    assert_error(await client.get("/jobs/no-such-job"), 404)
    assert_error(await client.get("/jobs/no-such-job/download"), 404)


async def test_catalog(client, course: Course):
    catalog = (await client.get("/catalog")).json()
    assert_shape(
        catalog,
        {"release": str, "revision_id": int, "collections": list, "formats": list, "download_formats": list},
    )
    assert catalog["release"] == "2026.12"
    assert_each(catalog["collections"], {"id": str, "name": str, "description": str, "lessons": list, "kanji_count": int, "downloads": dict})
    collection = catalog["collections"][0]
    # Hidden lessons are not listed for learners.
    assert [lesson["key"] for lesson in collection["lessons"]] == ["1", "2"]
    assert_each(collection["lessons"], {"key": str, "name": str, "kanji": list, "order": int, "downloads": dict})
    assert collection["kanji_count"] == 3


async def test_catalog_on_an_empty_database(client):
    catalog = await client.get("/catalog")
    assert catalog.status_code == 200, catalog.text
    assert catalog.json()["collections"] == []


async def test_mobile_deck(client, course: Course):
    deck = await client.get(f"/catalog/decks/{course.collection_id}/1.json")
    assert deck.status_code == 200, deck.text
    assert_each(deck.json(), {"kanji": str, "kunyomi": str, "onyomi": str, "vocab": list})
    assert [k["kanji"] for k in deck.json()] == ["一", "二"]
    assert_each(deck.json()[0]["vocab"], {"tango": str, "imi": str})
    assert (await client.get(f"/catalog/decks/{course.collection_id}/99.json")).json() == []
    assert_error(await client.get("/catalog/decks/no-such-course/1.json"), 404)


async def test_app_library_document(client, course: Course):
    response = await client.get(f"/catalog/collections/{course.collection_id}/app.json")
    assert response.status_code == 200, response.text
    doc = response.json()
    assert_shape(doc, {"release": str, "revision_id": int, "collection": {"id": str, "name": str, "description": str}, "lessons": list, "kanji": list})
    assert_each(doc["kanji"], {"id": str, "char": str, "meaning": dict, "onyomi": list, "kunyomi": list, "tags": list, "lesson": str, "words": list})
    assert_each(doc["kanji"][0]["words"], {"id": str, "tango": str, "meaning": dict, "labels": list, "tags": list, "level": int})

    etag = response.headers["etag"]
    assert (await client.get(f"/catalog/collections/{course.collection_id}/app.json", headers={"If-None-Match": etag})).status_code == 304
    assert_error(await client.get("/catalog/collections/no-such-course/app.json"), 404)


async def test_app_library_without_data(client):
    assert_error(await client.get("/catalog/collections/anything/app.json"), 404)


async def test_export(client, course: Course):
    export = (await client.get("/export")).json()
    assert_shape(export, {"revision_id": int, "attribution": str, "kanji": list, "vocab": list, "collection": list})
    assert [k["id"] for k in export["kanji"]] == sorted(k["id"] for k in export["kanji"])
    assert {k["char"] for k in export["kanji"]} == {"一", "二", "三"}
    assert len(export["vocab"]) == 5
