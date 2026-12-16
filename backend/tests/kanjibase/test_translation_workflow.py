"""Filling translation gaps: proposing one language's text, finding what is
missing or outdated, and reviewers per language."""

from __future__ import annotations

import json
from types import SimpleNamespace

from conftest import ANON, ANON_OTHER, seed
from test_translations import _store_combined

from kanjibase import cli
from kanjibase.domain.documents import EntityType
from kanjibase.domain.translations import translation_id

WORD = {
    "kanji": "一",
    "tango": "一<いち>",
    "meaning": {"cs": "jedna"},
    "examples": [{"text": "一つ。", "translation": "Jedna věc."}],
    "notes": [{"label": "Pozn.", "text": "číslovka"}],
}
KANJI = {"char": "一", "meaning": {"cs": "jedna", "en": "one"}, "onyomi": ["イチ"]}


async def _seed_word(client, reviewer_headers) -> dict:
    await seed(
        client,
        reviewer_headers,
        [{"op": "create", "entity_type": "kanji", "data": KANJI}, {"op": "create", "entity_type": "vocab", "data": WORD}],
    )
    return (await client.get("/kanji/一")).json()["vocab"][0]


def _hr(word_id: str, **text) -> dict:
    return {"target_type": "vocab", "target_id": word_id, "lang": "hr", **text}


def _text(op: str, doc: dict) -> dict:
    return {"op": op, "entity_type": "translation", "entity_id": translation_id(doc["target_id"], doc["lang"]), "data": doc}


async def _propose(client, changes: list[dict], headers=ANON):
    return await client.post("/proposals", json={"changes": changes}, headers=headers)


async def _gaps(client, word_id: str) -> dict:
    response = await client.get(f"/translations/entries/{word_id}")
    assert response.status_code == 200, response.text
    return response.json()["translations"]


async def test_anyone_proposes_a_translation_and_it_joins_the_entry(client, reviewer_headers):
    word = await _seed_word(client, reviewer_headers)
    hr = _hr(
        word["id"],
        meaning="jedan",
        examples=[{"text": "一つ。", "translation": "Jedna stvar."}],
        notes=[{"label": "Bilj.", "text": "broj"}],
    )
    response = await _propose(client, [_text("create", hr)])
    assert response.status_code == 201, response.text
    proposal = (await client.get(f"/proposals/{response.json()['id']}")).json()
    [change] = proposal["changes"]
    assert change["entity_type"] == "translation" and change["key"] == "一 (hr)"
    assert change["target"] == {"id": word["id"], "type": "vocab", "lang": "hr"}
    assert proposal["checks"] is not None, "checked as the word with its Croatian text in place"

    merged = await client.post(f"/proposals/{proposal['id']}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text
    data = (await client.get("/kanji/一")).json()["vocab"][0]["data"]
    assert data["meaning"] == {"cs": "jedna", "hr": "jedan"}
    assert data["examples"] == [{"text": "一つ。", "translation": "Jedna věc."}], "Czech stays the composed text"

    texts = await _gaps(client, word["id"])
    assert texts["hr"]["data"]["examples"] == [{"text": "一つ。", "translation": "Jedna stvar."}]
    assert texts["hr"]["complete"] and texts["hr"]["missing"] == []
    assert texts["en"]["exists"] is False and texts["en"]["missing"] == ["meaning", "notes.0", "examples.0"]

    history = (await client.get(f"/entities/{word['id']}/history")).json()
    assert history[0]["data"]["meaning"]["hr"] == "jedan", "the translation is part of the word's history"


async def test_a_translation_edit_conflicts_only_with_the_same_language(client, reviewer_headers):
    word = await _seed_word(client, reviewer_headers)
    await seed(client, reviewer_headers, [_text("create", _hr(word["id"], meaning="jedan"))])
    first = (await _propose(client, [_text("update", _hr(word["id"], meaning="jedan, prvi"))])).json()
    second = (await _propose(client, [_text("update", _hr(word["id"], meaning="jedinica"))], ANON_OTHER)).json()
    composed = {**word["data"], "meaning": {"cs": "jednička", "hr": "jedan"}}
    czech = (await _propose(client, [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": composed}])).json()

    assert (await client.post(f"/proposals/{first['id']}/merge", json={}, headers=reviewer_headers)).status_code == 200
    change = (await client.get(f"/proposals/{second['id']}")).json()["changes"][0]
    assert change["state"] == "conflict" and change["conflicts"] == ["meaning"]
    change = (await client.get(f"/proposals/{czech['id']}")).json()["changes"][0]
    assert change["state"] == "rebased", change["conflicts"]
    assert (await client.post(f"/proposals/{czech['id']}/merge", json={}, headers=reviewer_headers)).status_code == 200
    meaning = (await client.get("/kanji/一")).json()["vocab"][0]["data"]["meaning"]
    assert meaning == {"cs": "jednička", "hr": "jedan, prvi"}


async def test_translation_proposals_are_checked(client, reviewer_headers):
    word = await _seed_word(client, reviewer_headers)

    async def status(change: dict) -> tuple[int, str]:
        response = await _propose(client, [change])
        return response.status_code, response.text

    assert (await status(_text("create", {**_hr(word["id"], meaning="x"), "lang": "de"})))[0] == 422
    assert (await status(_text("create", _hr("no-such-entry", meaning="x"))))[0] == 404
    assert (await status(_text("create", {**_hr(word["id"], meaning="x"), "target_type": "kanji"})))[0] == 422
    assert (await status({**_text("create", _hr(word["id"], meaning="x")), "entity_id": translation_id(word["id"], "en")}))[0] == 422
    code, text = await status(_text("create", _hr(word["id"], meaning="x", lessons=[{"key": "1", "name": "L"}])))
    assert code == 422 and "lessons" in text
    assert (await status(_text("create", _hr(word["id"]))))[0] == 422, "an empty translation"
    assert (await status(_text("create", {**_hr(word["id"], meaning="jedna"), "lang": "cs"})))[0] == 409, "cs exists already"
    assert (await status(_text("update", _hr(word["id"], meaning="x"))))[0] == 404, "no hr text to update yet"

    both = [
        _text("create", _hr(word["id"], meaning="jedan")),
        {"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": {**word["data"], "position": 3}},
    ]
    response = await _propose(client, both)
    assert response.status_code == 422 and "separately" in response.text


async def test_changing_the_entry_makes_its_translations_outdated(client, reviewer_headers):
    word = await _seed_word(client, reviewer_headers)
    hr = _hr(word["id"], meaning="jedan", examples=[{"text": "一つ。", "translation": "Jedna stvar."}])
    await seed(client, reviewer_headers, [_text("create", hr)])
    assert not (await _gaps(client, word["id"]))["hr"]["outdated"]

    word = (await client.get("/kanji/一")).json()["vocab"][0]
    edited = {**word["data"], "examples": [{"text": "一つだけ。", "translation": "Jen jedna."}]}
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": edited}])
    texts = await _gaps(client, word["id"])
    assert texts["cs"]["outdated"] is False, "written along with the change"
    assert texts["hr"]["outdated"] is True
    assert texts["hr"]["orphans"] == ["examples:一つ。"], "the old sentence's translation is left over"
    assert texts["hr"]["missing"] == ["notes.0", "examples.0"]
    listed = (await client.get("/translations/gaps", params={"lang": "hr", "status": "outdated"})).json()
    assert [i["id"] for i in listed["items"]] == [word["id"]]

    fixed = _hr(
        word["id"],
        meaning="jedan",
        examples=[{"text": "一つだけ。", "translation": "Samo jedna."}],
        notes=[{"label": "Bilj.", "text": "broj"}],
    )
    await seed(client, reviewer_headers, [_text("update", fixed)])
    texts = await _gaps(client, word["id"])
    assert texts["hr"]["complete"] and texts["hr"]["orphans"] == []

    # Still right after the next change: confirming the same text clears "outdated".
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": {**edited, "labels": ["meishi"]}}])
    assert (await _gaps(client, word["id"]))["hr"]["outdated"]
    await seed(client, reviewer_headers, [_text("update", fixed)])
    assert not (await _gaps(client, word["id"]))["hr"]["outdated"]
    unchanged = await _propose(client, [_text("update", fixed)])
    assert unchanged.status_code == 422, "an up-to-date text proposed again changes nothing"


async def test_gaps_have_no_reference_language(client, reviewer_headers):
    """A word added in English only is missing in Czech, as the other way round."""
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": KANJI}])
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "vocab", "data": {"kanji": "一", "tango": "一<いち>", "meaning": {"en": "one"}}}])
    cs = (await client.get("/translations/gaps", params={"lang": "cs", "status": "missing", "type": "vocab"})).json()
    assert cs["total"] == 1 and cs["items"][0]["translations"]["cs"]["missing"] == ["meaning"]
    en = (await client.get("/translations/gaps", params={"lang": "en", "status": "missing"})).json()
    assert en["total"] == 0
    assert (await client.get("/translations/gaps", params={"lang": "de"})).status_code == 422
    assert (await client.get("/translations/gaps", params={"lang": "en", "status": "nope"})).status_code == 422


async def test_coverage_per_language_and_collection(client, reviewer_headers):
    word = await _seed_word(client, reviewer_headers)
    course = {"name": "Kurz", "lessons": [{"key": "1", "name": "Lekce", "kanji": ["一"]}]}
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "collection", "data": course},
            {"op": "create", "entity_type": "kanji", "data": {"char": "二", "meaning": {"cs": "dva"}}},
        ],
    )
    await seed(client, reviewer_headers, [_text("create", _hr(word["id"], meaning="jedan"))])
    everything = (await client.get("/translations/coverage")).json()
    assert everything["total"] == 3
    assert everything["overall"]["cs"] == {"exists": 3, "complete": 3, "missing": 0, "outdated": 0, "orphans": 0, "percent": 100.0}
    assert everything["overall"]["hr"]["exists"] == 1 and everything["overall"]["hr"]["percent"] == 33.3
    assert everything["overall"]["en"]["exists"] == 1

    collection_id = (await client.get("/entities", params={"type": "collection"})).json()["items"][0]["id"]
    course_cover = (await client.get("/translations/coverage", params={"collection": collection_id})).json()
    assert course_cover["total"] == 2, "一 and its word, not 二"
    assert course_cover["types"]["collection"]["languages"]["cs"]["exists"] == 1
    assert course_cover["overall"]["hr"]["exists"] == 1
    assert (await client.get("/translations/coverage", params={"collection": word["id"]})).status_code == 404


async def test_translating_an_entry_written_before_the_split(client, reviewer_headers):
    word_id = await _store_combined(EntityType.vocab, {**WORD, "anki_guid": "g"}, "一", parent="一")
    texts = await _gaps(client, word_id)
    assert texts["cs"]["data"]["meaning"] == "jedna"
    await seed(client, reviewer_headers, [_text("create", _hr(word_id, meaning="jedan"))])
    await seed(client, reviewer_headers, [_text("update", {**texts["cs"]["data"], "meaning": "jednička"})])
    entity = (await client.get(f"/entities/{word_id}")).json()
    assert entity["data"]["meaning"] == {"cs": "jednička", "hr": "jedan"}
    assert entity["data"]["examples"] == WORD["examples"] and entity["data"]["notes"][0]["text"] == "číslovka"


async def _language_reviewer(client, admin_headers, languages: list[str]) -> dict:
    created = await client.post(
        "/users",
        json={"username": "croat", "password": "password123", "review_languages": languages},
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["review_languages"] == languages and created.json()["role"] == "contributor"
    token = (await client.post("/auth/login", json={"username": "croat", "password": "password123"})).json()
    return {"Authorization": f"Bearer {token['access_token']}"}


async def test_language_reviewers_merge_only_their_languages(client, reviewer_headers, admin_headers):
    word = await _seed_word(client, reviewer_headers)
    croat = await _language_reviewer(client, admin_headers, ["hr"])

    hr = (await _propose(client, [_text("create", _hr(word["id"], meaning="jedan"))])).json()
    assert (await client.get(f"/proposals/{hr['id']}", headers=croat)).json()["permissions"]["review"] is True
    assert (await client.post(f"/proposals/{hr['id']}/merge", json={}, headers=croat)).status_code == 200

    meaning_only = {**word["data"], "meaning": {"cs": "jedna", "hr": "jedan, prvi"}}
    composed = (await _propose(client, [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": meaning_only}])).json()
    assert (await client.post(f"/proposals/{composed['id']}/merge", json={}, headers=croat)).status_code == 200

    czech = {**word["data"], "meaning": {"cs": "jednička", "hr": "jedan, prvi"}}
    other = (await _propose(client, [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": czech}])).json()
    assert (await client.get(f"/proposals/{other['id']}", headers=croat)).json()["permissions"]["review"] is False
    for action in ("merge", "reject", "request-changes"):
        response = await client.post(f"/proposals/{other['id']}/{action}", json={}, headers=croat)
        assert response.status_code == 403, (action, response.text)
    bulk = (await client.post("/proposals/bulk", json={"ids": [other["id"]], "action": "merge"}, headers=croat)).json()
    assert bulk[0]["ok"] is False

    structure = {**word["data"], "labels": ["meishi"]}
    base_edit = (await _propose(client, [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": structure}])).json()
    assert (await client.post(f"/proposals/{base_edit['id']}/merge", json={}, headers=croat)).status_code == 403

    hr_again = (await _propose(client, [_text("update", _hr(word["id"], meaning="jedan"))])).json()
    change_id = (await client.get(f"/proposals/{hr_again['id']}")).json()["changes"][0]["id"]
    moved = {**_hr(word["id"], meaning="jedna"), "lang": "cs"}
    response = await client.post(f"/proposals/{hr_again['id']}/merge", json={"overrides": {str(change_id): moved}}, headers=croat)
    assert response.status_code == 422, "an override cannot move a text to another language"


async def test_review_languages_must_be_configured(client, admin_headers, contributor_headers):
    users = (await client.get("/users", headers=admin_headers)).json()
    contributor = next(u for u in users if u["username"] == "contrib")
    response = await client.patch(f"/users/{contributor['id']}", json={"review_languages": ["de"]}, headers=admin_headers)
    assert response.status_code == 422
    response = await client.patch(f"/users/{contributor['id']}", json={"review_languages": ["hr", "en"]}, headers=admin_headers)
    assert response.json()["review_languages"] == ["en", "hr"], "kept in configured order"
    assert (await client.get("/auth/me", headers=contributor_headers)).json()["review_languages"] == ["en", "hr"]


async def test_translations_are_not_listed_as_entries(client, reviewer_headers):
    word = await _seed_word(client, reviewer_headers)
    await seed(client, reviewer_headers, [_text("create", _hr(word["id"], meaning="jedan"))])
    assert (await client.get("/entities", params={"type": "translation"})).status_code == 422
    assert "translation" not in (await client.get("/meta")).json()["entity_types"]
    export = (await client.get("/export")).json()
    assert export["vocab"][0]["meaning"] == {"cs": "jedna", "hr": "jedan"}
    assert ("hr", word["id"]) in {(t["lang"], t["target_id"]) for t in export["translation"]}, "kept apart from the entries"


async def test_a_proposed_translation_can_be_edited_and_removed(client, reviewer_headers):
    word = await _seed_word(client, reviewer_headers)
    created = (await _propose(client, [_text("create", _hr(word["id"], meaning="jedn"))])).json()
    change_id = (await client.get(f"/proposals/{created['id']}")).json()["changes"][0]["id"]

    fixed = await client.put(f"/proposals/{created['id']}/changes/{change_id}", json={"data": _hr(word["id"], meaning="jedan")}, headers=ANON)
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()["changes"][0]["data"]["meaning"] == "jedan"
    moved = await client.put(f"/proposals/{created['id']}/changes/{change_id}", json={"data": {**_hr(word["id"], meaning="jedan"), "lang": "en"}}, headers=ANON)
    assert moved.status_code == 422
    emptied = await client.put(f"/proposals/{created['id']}/changes/{change_id}", json={"data": _hr(word["id"])}, headers=ANON)
    assert emptied.status_code == 422
    assert (await client.post(f"/proposals/{created['id']}/merge", json={}, headers=reviewer_headers)).status_code == 200

    removed = await _propose(client, [{"op": "delete", "entity_type": "translation", "entity_id": translation_id(word["id"], "hr")}])
    assert removed.status_code == 201, removed.text
    assert (await client.post(f"/proposals/{removed.json()['id']}/merge", json={}, headers=reviewer_headers)).status_code == 200
    assert (await _gaps(client, word["id"]))["hr"]["data"] is None
    assert (await client.get("/kanji/一")).json()["vocab"][0]["data"]["meaning"] == {"cs": "jedna"}


async def test_a_language_reviewers_override_cannot_undo_other_edits(client, reviewer_headers, admin_headers):
    """An override replaces the current entry: measured against what the proposer
    saw, a Croatian-only override would quietly revert a later Czech edit."""
    word = await _seed_word(client, reviewer_headers)
    croat = await _language_reviewer(client, admin_headers, ["hr"])
    seen = word["data"]
    proposal = (await _propose(client, [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": {**seen, "meaning": {"cs": "jedna", "hr": "jedan"}}}])).json()
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "vocab", "entity_id": word["id"], "data": {**seen, "labels": ["meishi"], "meaning": {"cs": "jednička"}}}])
    change_id = (await client.get(f"/proposals/{proposal['id']}")).json()["changes"][0]["id"]

    stale = {**seen, "meaning": {"cs": "jedna", "hr": "jedan, prvi"}}
    response = await client.post(f"/proposals/{proposal['id']}/merge", json={"overrides": {str(change_id): stale}}, headers=croat)
    assert response.status_code == 403, response.text
    current = (await client.get(f"/entities/{word['id']}")).json()["data"]
    assert current["labels"] == ["meishi"] and current["meaning"] == {"cs": "jednička"}

    fair = {**current, "meaning": {"cs": "jednička", "hr": "jedan, prvi"}}
    response = await client.post(f"/proposals/{proposal['id']}/merge", json={"overrides": {str(change_id): fair}}, headers=croat)
    assert response.status_code == 200, response.text


async def test_backups_keep_every_languages_text(client, reviewer_headers, tmp_path):
    word = await _seed_word(client, reviewer_headers)
    hr = _hr(word["id"], meaning="jedan", examples=[{"text": "一つ。", "translation": "Jedna stvar."}])
    await seed(client, reviewer_headers, [_text("create", hr)])

    [stored] = [t for t in (await client.get("/export")).json()["translation"] if t["lang"] == "hr"]
    assert stored["id"] == translation_id(word["id"], "hr") and stored["examples"][0]["translation"] == "Jedna stvar."

    await cli._export(SimpleNamespace(directory=tmp_path))
    mirrored = json.loads((tmp_path / "translation" / f"hr__{stored['id']}.json").read_text(encoding="utf-8"))
    assert mirrored["examples"][0]["translation"] == "Jedna stvar."


async def test_a_text_of_an_entry_written_before_the_split_can_be_removed(client, reviewer_headers):
    word_id = await _store_combined(EntityType.vocab, {**WORD, "meaning": {"cs": "jedna", "en": "one"}}, "一", parent="一")
    remove = {"op": "delete", "entity_type": "translation", "entity_id": translation_id(word_id, "en"), "data": None}
    await seed(client, reviewer_headers, [remove])
    assert (await client.get(f"/entities/{word_id}")).json()["data"]["meaning"] == {"cs": "jedna"}


async def _ordering(client, reviewer_headers, name: str) -> dict:
    data = {"name": name, "description": "popis", "lessons": [{"key": "1", "name": "Lekce 1", "order": 1, "kanji": []}]}
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "collection", "data": data}])
    [collection] = (await client.get("/entities", params={"type": "collection"})).json()["items"]
    return collection


def _cs_ordering(collection_id: str, **text) -> dict:
    return {"target_type": "collection", "target_id": collection_id, "lang": "cs", **text}


async def test_renaming_through_the_primary_text_renames_the_entry(client, reviewer_headers):
    collection = await _ordering(client, reviewer_headers, "Kurz A")
    lessons = [{"key": "1", "name": "Lekce 1"}]
    await seed(client, reviewer_headers, [_text("update", _cs_ordering(collection["id"], name="Kurz B", description="popis", lessons=lessons))])

    found = (await client.get("/entities", params={"type": "collection", "keys": "Kurz B"})).json()["items"]
    assert [c["id"] for c in found] == [collection["id"]]
    revision = (await client.get(f"/entities/{collection['id']}/history")).json()[0]["revision_id"]
    changes = (await client.get(f"/revisions/{revision}")).json()["changes"]
    assert [c["key"] for c in changes if c["entity_id"] == collection["id"]] == ["Kurz B"]


async def test_the_primary_text_keeps_what_an_entry_requires(client, reviewer_headers):
    collection = await _ordering(client, reviewer_headers, "Kurz A")
    lessons = [{"key": "1", "name": "Lekce 1"}]

    no_name = await _propose(client, [_text("update", _cs_ordering(collection["id"], name="", description="popis", lessons=lessons))])
    assert no_name.status_code == 422 and "name" in no_name.text
    removed = {"op": "delete", "entity_type": "translation", "entity_id": translation_id(collection["id"], "cs"), "data": None}
    assert (await _propose(client, [removed])).status_code == 422

    renamed = await _propose(client, [_text("update", _cs_ordering(collection["id"], name="Kurz B", description="", lessons=lessons))])
    assert renamed.status_code == 201, "a description is optional"
