"""Reading content: entities, kanji, history, revisions, releases, reference data."""

from __future__ import annotations

from conftest import seed

from contract.conftest import Course
from contract.helpers import ANY, assert_each, assert_error, assert_shape

ENTITY = {"id": str, "type": str, "key": str, "data": dict, "revision_id": int, "created_revision_id": int}
KANJI_DATA = {"char": str, "meaning": dict, "onyomi": list, "kunyomi": list, "radical": ANY, "significance": int, "notes": list, "tags": list}
VOCAB_DATA = {
    "kanji": str,
    "anchor": ANY,
    "tango": str,
    "meaning": dict,
    "labels": list,
    "examples": list,
    "significance": int,
    "position": int,
    "notes": list,
    "anki_guid": str,
    "tags": list,
}
DIFF = {"field": str, "before": ANY, "after": ANY}
REVISION = {"id": int, "message": str, "proposal_id": ANY, "proposer": ANY, "merged_by": ANY, "created_at": str}


async def test_stats(client, course: Course):
    stats = (await client.get("/stats")).json()
    assert_shape(stats, {"counts": dict, "open_proposals": int, "head_revision": int, "head_at": str})
    assert stats["counts"] == {"collection": 1, "kanji": 3, "vocab": 5}
    assert stats["head_revision"] == course.revision_id


async def test_stats_on_an_empty_database(client):
    response = await client.get("/stats")
    assert response.status_code == 200, response.text
    assert response.json()["open_proposals"] == 0


async def test_meta(client):
    meta = (await client.get("/meta")).json()
    assert_shape(
        meta,
        {"labels": list, "licenses": list, "entity_types": list, "languages": list, "primary_language": str, "attribution": str, "reference": dict},
    )
    assert set(meta["entity_types"]) == {"kanji", "vocab", "collection", "asset"}
    assert meta["languages"][0] == meta["primary_language"], "editors list the primary language first"
    assert "unknown" in meta["licenses"] and "godan" in meta["labels"]


async def test_entities_list_and_filters(client, course: Course):
    vocab = (await client.get("/entities", params={"type": "vocab"})).json()
    assert_shape(vocab, {"total": int, "items": list})
    assert vocab["total"] == 5
    assert_each(vocab["items"], ENTITY)
    for item in vocab["items"]:
        assert_shape(item["data"], VOCAB_DATA)

    kanji = (await client.get("/entities", params={"type": "kanji"})).json()
    assert {k["key"] for k in kanji["items"]} == {"一", "二", "三"}
    for item in kanji["items"]:
        assert_shape(item["data"], KANJI_DATA)

    page = (await client.get("/entities", params={"type": "vocab", "limit": 2, "offset": 0})).json()
    assert page["total"] == 5 and len(page["items"]) == 2

    by_key = (await client.get("/entities", params=[("type", "kanji"), ("keys", "二"), ("keys", "三")])).json()
    assert {k["key"] for k in by_key["items"]} == {"二", "三"}

    searched = (await client.get("/entities", params={"type": "vocab", "q": "dvanáct"})).json()
    assert [v["key"] for v in searched["items"]] == ["一二"]

    assert_error(await client.get("/entities", params={"type": "nonsense"}), 422)
    assert_error(await client.get("/entities", params={"limit": 0}), 422)


async def test_entity_by_id(client, course: Course):
    kanji_id = course.kanji_ids["一"]
    entity = (await client.get(f"/entities/{kanji_id}")).json()
    assert_shape(entity, ENTITY)
    assert entity["id"] == kanji_id and entity["type"] == "kanji" and entity["data"]["char"] == "一"
    assert_error(await client.get("/entities/00000000-0000-0000-0000-000000000000"), 404)


async def test_entity_history(client, course: Course, reviewer_headers):
    kanji_id = course.kanji_ids["一"]
    proposal = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "kanji", "entity_id": kanji_id, "data": {"char": "一", "meaning": {"cs": "jednička"}, "onyomi": ["イチ"], "kunyomi": ["ひと・つ"]}}]},
        headers=reviewer_headers,
    )
    await client.post(f"/proposals/{proposal.json()['id']}/merge", json={}, headers=reviewer_headers)

    history = (await client.get(f"/entities/{kanji_id}/history")).json()
    assert_each(history, {"revision_id": int, "message": str, "proposer": ANY, "merged_by": ANY, "created_at": str, "op": str, "data": dict, "diff": list})
    assert [h["op"] for h in history] == ["update", "create"]
    assert {"field": "meaning.cs", "before": "jedna", "after": "jednička"} in history[0]["diff"]
    assert_error(await client.get("/entities/00000000-0000-0000-0000-000000000000/history"), 404)


async def test_kanji_detail(client, course: Course):
    detail = (await client.get("/kanji/一")).json()
    assert_shape(detail, {"kanji": ENTITY, "vocab": list, "reference": dict, "open_proposals": list})
    assert {v["data"]["tango"] for v in detail["vocab"]} == {"一<いち>", "一<ひと>つ"}
    assert_shape(detail["reference"], {"kanjidic": dict, "radical": dict})
    assert detail["reference"]["radical"]["number"] == 1
    assert_error(await client.get("/kanji/四"), 404)


async def test_kanji_detail_lists_open_proposals(client, course: Course):
    proposal = await client.post(
        "/proposals",
        json={"changes": [{"op": "update", "entity_type": "kanji", "entity_id": course.kanji_ids["一"], "data": {"char": "一", "meaning": {"cs": "první"}, "onyomi": ["イチ"], "kunyomi": ["ひと・つ"]}}]},
        headers={"X-KB-Client": "browser-x"},
    )
    detail = (await client.get("/kanji/一")).json()
    assert detail["open_proposals"] == [proposal.json()["id"]]


async def test_kana_words(client, reviewer_headers, course: Course):
    assert (await client.get("/kana")).json() == []
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "vocab", "data": {"kanji": None, "tango": "ありがとう", "meaning": {"cs": "děkuji"}}},
            {"op": "create", "entity_type": "vocab", "data": {"kanji": None, "anchor": "一", "tango": "いっぱい", "meaning": {"cs": "plno"}}},
        ],
    )
    kana = (await client.get("/kana")).json()
    assert_each(kana, {"id": str, "data": dict})
    assert {(k["data"]["tango"], k["data"]["anchor"]) for k in kana} == {("ありがとう", None), ("いっぱい", "一")}


async def test_revisions(client, course: Course):
    revisions = (await client.get("/revisions")).json()
    assert_each(revisions, {**REVISION, "change_count": int})
    assert revisions[0]["id"] == course.revision_id and revisions[0]["change_count"] == 9

    detail = (await client.get(f"/revisions/{course.revision_id}")).json()
    assert_shape(detail, {**REVISION, "changes": list})
    assert_each(detail["changes"], {"entity_id": str, "entity_type": str, "key": str, "op": str, "diff": list})
    assert_each(detail["changes"][0]["diff"], DIFF)

    assert_error(await client.get("/revisions/999"), 404)
    assert_error(await client.get("/revisions", params={"limit": 500}), 422)


async def test_releases(client, course: Course, admin_headers):
    releases = (await client.get("/releases")).json()
    assert_each(releases, {"tag": str, "revision_id": int, "notes": ANY, "created_at": str})
    assert [r["tag"] for r in releases] == ["2026.12"]

    assert_error(await client.post("/releases", json={"tag": "2026.12"}, headers=admin_headers), 409)
    assert_error(await client.post("/releases", json={"tag": "  "}, headers=admin_headers), 422)

    second = await client.post("/releases", json={"tag": "2027.01"}, headers=admin_headers)
    assert second.status_code == 201, second.text
    assert_shape(second.json(), {"tag": str, "revision_id": int})
    assert [r["tag"] for r in (await client.get("/releases")).json()] == ["2027.01", "2026.12"]


async def test_reference_kanji_word_and_radicals(client):
    kanji = (await client.get("/reference/kanji/一")).json()
    assert_shape(kanji, {"kanjidic": dict, "radical": dict, "radical_source": str})
    assert kanji["kanjidic"]["strokes"] == 1

    word = (await client.get("/reference/word", params={"surface": "一つ"})).json()
    assert_shape(word, {"surface": str, "readings": list})
    assert_each(word["readings"], {"reading": str, "furigana": str, "irregular": bool})
    assert word["readings"][0]["furigana"] == "一<ひと>つ"
    assert_error(await client.get("/reference/word"), 422)

    radicals = (await client.get("/reference/radicals")).json()
    assert_each(radicals, {"number": int, "radical": str, "strokes": int, "meaning": dict})
    assert len(radicals) == 214
    assert [r["number"] for r in radicals] == sorted(r["number"] for r in radicals)


async def test_furigana_parse(client):
    parsed = (await client.post("/furigana/parse", json={"text": "一<ひと>つ"})).json()
    assert_shape(parsed, {"surface": str, "reading": str, "segments": list, "errors": list, "html": str})
    assert parsed["surface"] == "一つ" and parsed["reading"] == "ひとつ" and parsed["errors"] == []
    assert parsed["html"] == "<ruby>一<rt>ひと</rt></ruby>つ"

    broken = (await client.post("/furigana/parse", json={"text": "一<ひと"})).json()
    assert broken["errors"]
