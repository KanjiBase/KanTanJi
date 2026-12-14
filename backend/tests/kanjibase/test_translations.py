"""Entry texts stored as translation entities, one per entry and language.

The API keeps showing composed documents (the contract suite pins that); these
tests pin what changes underneath: how texts are stored, merged, versioned and
moved over from entries written before the split.
"""

from __future__ import annotations

from conftest import ANON, ANON_OTHER, kanji_doc, seed, vocab_doc
from sqlalchemy import select

from kanjibase.db import session as db_session
from kanjibase.db.models import ChangeOp, Entity, EntityVersion, Revision
from kanjibase.domain.documents import EntityType, validate_document
from kanjibase.domain.translations import TRANSLATION, join, split, translation_id
from kanjibase.external.reference import ReferenceData
from kanjibase.repositories import ContentRepository
from kanjibase.services.content import ContentService, validated
from kanjibase.services.translations import apply_split, plan_split

LANGS = ["cs", "en"]

KANJI = {
    "char": "一",
    "meaning": {"cs": "jedna", "en": "one"},
    "onyomi": ["イチ"],
    "kunyomi": [],
    "notes": [{"label": "Pozn.", "text": "první číslice"}, {"label": "Mnemo", "text": "vodorovná čára", "significance": 1}],
}
WORD = {
    "kanji": "一",
    "tango": "一<いち>",
    "meaning": {"cs": "jedna"},
    "examples": [
        {"text": "一つ。", "translation": "Jedna věc."},
        {"text": "一つ。", "translation": "Jeden kus."},
        {"text": "一番。", "translation": ""},
    ],
}
COLLECTION = {
    "name": "Kurz",
    "description": "Popis",
    "lessons": [
        {"key": "1", "name": "Lekce 1", "kanji": ["一"]},
        {"key": "1", "name": "Lekce 1b", "order": 1},
        {"key": "2", "name": ""},
    ],
}
ASSET = {"title": "Obrázek", "description": "Popis", "attribution": "Autor", "file": "ab" * 32, "mime": "image/png", "size": 1}


def _round_trip(entity_type: EntityType, doc: dict) -> dict:
    composed = validate_document(entity_type, doc)
    base, translations = split(entity_type, composed, "id-1", {}, "cs")
    return join(entity_type, base, {k: v for k, v in translations.items() if v}, "cs", LANGS)


def test_split_and_join_give_back_the_document():
    for entity_type, doc in (
        (EntityType.kanji, KANJI),
        (EntityType.vocab, WORD),
        (EntityType.collection, COLLECTION),
        (EntityType.asset, ASSET),
    ):
        composed = validate_document(entity_type, doc)
        assert _round_trip(entity_type, doc) == composed, entity_type
        assert list(_round_trip(entity_type, doc)) == list(composed), "same field order, same JSON"


def test_the_base_document_holds_no_text():
    base, translations = split(EntityType.vocab, validate_document(EntityType.vocab, WORD), "w", {}, "cs")
    assert "meaning" not in base
    assert base["examples"] == [{"text": "一つ。"}, {"text": "一つ。"}, {"text": "一番。"}]
    assert translations["cs"]["meaning"] == "jedna"
    assert set(translations) == {"cs"}


def test_a_composed_edit_keeps_other_languages_texts():
    """The composed document carries only the primary language's notes and
    examples; writing it must not wipe the Croatian ones."""
    composed = validate_document(EntityType.kanji, KANJI)
    hr = {
        "target_type": "kanji",
        "target_id": "k",
        "lang": "hr",
        "meaning": "jedan",
        "notes": [{"label": "Bilj.", "text": "prva znamenka"}],
    }
    _, translations = split(EntityType.kanji, {**composed, "meaning": {**composed["meaning"], "hr": "jedan"}}, "k", {"hr": hr}, "cs")
    assert translations["hr"]["notes"] == [{"label": "Bilj.", "text": "prva znamenka"}]
    assert translations["hr"]["meaning"] == "jedan"

    _, translations = split(EntityType.kanji, composed, "k", {"hr": hr}, "cs")
    assert translations["hr"]["meaning"] == "", "a language left out of meaning loses its meaning"
    assert translations["hr"]["notes"], "but keeps its notes"

    _, translations = split(EntityType.kanji, composed, "k", {"hr": {**hr, "notes": []}}, "cs")
    assert translations["hr"] is None, "a translation without any text is deleted"


def test_the_primary_language_must_be_configured(monkeypatch):
    import pytest
    from pydantic import ValidationError

    from kanjibase.core.config import Settings

    monkeypatch.setenv("KANJIBASE_LANGUAGES", '["en", "hr"]')
    with pytest.raises(ValidationError, match="not one of KANJIBASE_LANGUAGES"):
        Settings(primary_language="cs")
    assert Settings(primary_language="hr").languages == ["en", "hr"]


async def test_meta_lists_the_content_languages(client):
    meta = (await client.get("/meta")).json()
    assert meta["languages"] == ["cs", "en", "hr"] and meta["primary_language"] == "cs"


def test_empty_meanings_are_left_out():
    assert validate_document(EntityType.kanji, {**KANJI, "meaning": {"cs": "jedna", "en": ""}})["meaning"] == {"cs": "jedna"}


async def _rows(entity_type: str | None = None) -> list[Entity]:
    async with db_session.session_scope() as session:
        stmt = select(Entity)
        if entity_type:
            stmt = stmt.where(Entity.type == entity_type)
        return list((await session.execute(stmt)).scalars().all())


async def _kanji(client, char="一") -> dict:
    response = await client.get(f"/kanji/{char}")
    assert response.status_code == 200, response.text
    return response.json()["kanji"]


async def test_texts_are_stored_as_one_translation_per_language(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": KANJI}])
    kanji = await _kanji(client)
    assert kanji["data"] == validate_document(EntityType.kanji, KANJI)

    [base] = await _rows("kanji")
    assert "meaning" not in base.data and all("text" not in n for n in base.data["notes"])
    translations = {t.data["lang"]: t for t in await _rows(TRANSLATION)}
    assert set(translations) == {"cs", "en"}
    assert translations["cs"].id == translation_id(base.id, "cs")
    assert translations["cs"].data["notes"][0] == {"label": "Pozn.", "text": "první číslice"}
    assert translations["en"].data["meaning"] == "one" and translations["en"].data["notes"] == []

    stats = (await client.get("/stats")).json()
    assert stats["counts"] == {"kanji": 1}, "translations are not entries of their own"
    listed = (await client.get("/entities", params={"type": "kanji"})).json()
    assert [i["data"]["meaning"] for i in listed["items"]] == [{"cs": "jedna", "en": "one"}]


async def test_search_finds_translated_meanings(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": KANJI}])
    found = (await client.get("/entities", params={"type": "kanji", "q": "one"})).json()
    assert [i["key"] for i in found["items"]] == ["一"]


async def test_edits_to_different_languages_both_merge(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": KANJI}])
    kanji = await _kanji(client)
    doc = kanji["data"]

    def edit(meaning: dict) -> dict:
        return {"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": {**doc, "meaning": meaning}}

    czech = (await client.post("/proposals", json={"changes": [edit({"cs": "jednička", "en": "one"})]}, headers=ANON)).json()
    english = (await client.post("/proposals", json={"changes": [edit({"cs": "jedna", "en": "one, single"})]}, headers=ANON_OTHER)).json()
    assert (await client.post(f"/proposals/{czech['id']}/merge", json={}, headers=reviewer_headers)).status_code == 200

    detail = (await client.get(f"/proposals/{english['id']}")).json()
    assert detail["changes"][0]["state"] == "rebased", detail["changes"][0]["conflicts"]
    assert (await client.post(f"/proposals/{english['id']}/merge", json={}, headers=reviewer_headers)).status_code == 200
    assert (await _kanji(client))["data"]["meaning"] == {"cs": "jednička", "en": "one, single"}


async def test_edits_to_the_same_language_conflict_on_that_language(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": KANJI}])
    kanji = await _kanji(client)

    def edit(cs: str) -> dict:
        data = {**kanji["data"], "meaning": {"cs": cs, "en": "one"}}
        return {"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": data}

    first = (await client.post("/proposals", json={"changes": [edit("jednička")]}, headers=ANON)).json()
    second = (await client.post("/proposals", json={"changes": [edit("jedno")]}, headers=ANON_OTHER)).json()
    await client.post(f"/proposals/{first['id']}/merge", json={}, headers=reviewer_headers)
    change = (await client.get(f"/proposals/{second['id']}")).json()["changes"][0]
    assert change["state"] == "conflict"
    assert change["conflicts"] == ["meaning.cs"]


async def test_a_translation_only_edit_shows_in_history_and_revision(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": KANJI}])
    kanji = await _kanji(client)
    edited = {**kanji["data"], "meaning": {"cs": "jedna", "en": "one, single"}}
    merged = await seed(
        client, reviewer_headers, [{"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": edited}]
    )

    [base] = await _rows("kanji")
    assert base.revision_id == merged["merged_revision_id"], "the entry's revision follows its texts"
    async with db_session.session_scope() as session:
        written = (
            await session.execute(select(EntityVersion).where(EntityVersion.revision_id == merged["merged_revision_id"]))
        ).scalars().all()
    assert [(v.entity_type, v.op) for v in written] == [(TRANSLATION, ChangeOp.update)], "only the English row changed"

    history = (await client.get(f"/entities/{kanji['id']}/history")).json()
    assert [h["op"] for h in history] == ["update", "create"]
    assert history[0]["data"]["meaning"] == {"cs": "jedna", "en": "one, single"}
    assert history[0]["diff"] == [{"field": "meaning.en", "before": "one", "after": "one, single"}]
    assert history[1]["data"] == kanji["data"]

    revision = (await client.get(f"/revisions/{merged['merged_revision_id']}")).json()
    assert revision["changes"] == [
        {
            "entity_id": kanji["id"],
            "entity_type": "kanji",
            "key": "一",
            "op": "update",
            "diff": [{"field": "meaning.en", "before": "one", "after": "one, single"}],
        }
    ]


async def test_removing_a_language_deletes_its_translation(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc(meaning="jedna")}])
    kanji = await _kanji(client)
    with_en = {**kanji["data"], "meaning": {"cs": "jedna", "en": "one"}}
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": with_en}])
    assert {t.data["lang"] for t in await _rows(TRANSLATION)} == {"cs", "en"}
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": kanji["data"]}])
    assert {t.data["lang"] for t in await _rows(TRANSLATION)} == {"cs"}
    history = (await client.get(f"/entities/{kanji['id']}/history")).json()
    assert history[0]["diff"] == [{"field": "meaning.en", "before": "one", "after": None}]


async def test_deleting_an_entry_deletes_its_translations(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": KANJI}])
    kanji = await _kanji(client)
    merged = await seed(client, reviewer_headers, [{"op": "delete", "entity_type": "kanji", "entity_id": kanji["id"]}])
    assert await _rows() == []
    revision = (await client.get(f"/revisions/{merged['merged_revision_id']}")).json()
    assert [(c["key"], c["op"]) for c in revision["changes"]] == [("一", "delete")]
    history = (await client.get(f"/entities/{kanji['id']}/history")).json()
    assert [h["op"] for h in history] == ["delete", "create"] and history[0]["data"] is None


async def test_old_revisions_are_rebuilt_with_their_texts(client, reviewer_headers):
    first = await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": KANJI}])
    kanji = await _kanji(client)
    edited = {**kanji["data"], "meaning": {"cs": "jednička"}}
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": edited}])
    async with db_session.session_scope() as session:
        content = ContentRepository(session)
        then = await content.state_at(first["merged_revision_id"])
        now = await content.load_state()
    assert then.kanji_by_char["一"].data["meaning"] == {"cs": "jedna", "en": "one"}
    assert now.kanji_by_char["一"].data["meaning"] == {"cs": "jednička"}


# -- entries written before the split ------------------------------------------
async def _store_combined(entity_type: EntityType, doc: dict, key: str, parent: str | None = None) -> str:
    """An entry as stored before translations existed: text in its own document."""
    data = validated(entity_type, doc)
    async with db_session.session_scope() as session:
        revision = Revision(message="old import", change_count=1)
        session.add(revision)
        await session.flush()
        entity = Entity(type=entity_type.value, key=key, parent=parent, data=data, revision_id=revision.id, created_revision_id=revision.id)
        session.add(entity)
        await session.flush()
        session.add(
            EntityVersion(revision_id=revision.id, entity_id=entity.id, entity_type=entity.type, key=key, op=ChangeOp.create, data=data)
        )
        return entity.id


async def _split(dry_run: bool = False):
    async with db_session.session_scope() as session:
        content = ContentRepository(session)
        plan = plan_split(await content.combined_entities(), content.primary, content.languages)
        revision = None if dry_run else await apply_split(plan, ContentService(content, ReferenceData()))
        return plan, revision


async def test_entries_written_before_the_split_read_the_same(client, reviewer_headers, settings):
    kanji_id = await _store_combined(EntityType.kanji, KANJI, "一")
    word_id = await _store_combined(EntityType.vocab, WORD, "一", parent="一")
    before = {
        "kanji": await client.get("/kanji/一"),
        "export": await client.get("/export"),
        "history": await client.get(f"/entities/{kanji_id}/history"),
    }

    plan, _ = await _split(dry_run=True)
    assert {h.id for h in plan.ready} == {kanji_id, word_id} and plan.problems == []
    assert plan.translations == {("kanji", "cs"): 1, ("kanji", "en"): 1, ("vocab", "cs"): 1}
    assert await _rows(TRANSLATION) == [], "a dry run writes nothing"

    _, revision = await _split()
    assert revision is not None and revision.message == "Store entry texts as translations"
    assert all("meaning" not in r.data for r in await _rows("kanji") + await _rows("vocab"))
    assert len(await _rows(TRANSLATION)) == 3

    assert (await client.get("/kanji/一")).json()["kanji"]["data"] == before["kanji"].json()["kanji"]["data"]
    assert (await client.get("/export")).json()["kanji"] == before["export"].json()["kanji"]
    assert (await client.get("/export")).json()["vocab"] == before["export"].json()["vocab"]
    history = (await client.get(f"/entities/{kanji_id}/history")).json()
    assert history[1:] == before["history"].json()
    assert history[0]["diff"] == [], "the split changes no content"

    again, revision = await _split()
    assert again.ready == [] and revision is None, "running it twice does nothing"


async def test_a_merged_edit_splits_an_old_entry(client, reviewer_headers):
    kanji_id = await _store_combined(EntityType.kanji, KANJI, "一")
    data = {**validate_document(EntityType.kanji, KANJI), "meaning": {"cs": "jednička", "en": "one"}}
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "kanji", "entity_id": kanji_id, "data": data}])
    [base] = await _rows("kanji")
    assert "meaning" not in base.data
    assert (await _kanji(client))["data"]["meaning"] == {"cs": "jednička", "en": "one"}


async def test_split_reports_entries_it_cannot_take_apart(client):
    await _store_combined(EntityType.kanji, KANJI, "一")
    async with db_session.session_scope() as session:
        broken = Entity(type="kanji", key="二", data={"char": "二二", "meaning": {"cs": "dva"}}, revision_id=1, created_revision_id=1)
        session.add(broken)
    plan, _ = await _split()
    assert [p.key for p in plan.problems] == ["二"] and plan.problems[0].fields == ["char"]
    assert "二" in plan.summary()
    assert len(plan.ready) == 1


async def test_split_reports_entries_with_text_in_a_language_no_longer_configured(client, settings, monkeypatch):
    await _store_combined(EntityType.kanji, KANJI, "一")
    await _store_combined(EntityType.kanji, {**KANJI, "char": "二", "meaning": {"cs": "dva"}}, "二")
    monkeypatch.setattr(settings, "languages", ["cs", "hr"])
    plan, revision = await _split()
    assert [(p.key, p.fields) for p in plan.problems] == [("一", ["meaning.en"])]
    assert [h.key for h in plan.ready] == ["二"] and revision is not None


# -- what a proposal may not do -------------------------------------------------
async def test_meanings_only_in_configured_languages(client, reviewer_headers):
    bad = {"op": "create", "entity_type": "kanji", "data": {**KANJI, "meaning": {"cs": "jedna", "xx:cs": "?"}}}
    response = await client.post("/proposals", json={"changes": [bad]}, headers=ANON)
    assert response.status_code == 422 and "xx:cs" in response.json()["detail"]
    assert await _rows() == []

    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": KANJI}])
    with_hr = {**(await _kanji(client))["data"], "meaning": {"cs": "jedna", "hr": "jedan"}}
    kanji_id = (await _kanji(client))["id"]
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "kanji", "entity_id": kanji_id, "data": with_hr}])
    assert (await _kanji(client))["data"]["meaning"] == {"cs": "jedna", "hr": "jedan"}, "every configured language works"


async def test_commit_refuses_unconfigured_languages(settings):
    import pytest

    from kanjibase.core.errors import InvalidData
    from kanjibase.services.content import PlannedChange

    async with db_session.session_scope() as session:
        service = ContentService(ContentRepository(session), ReferenceData())
        doc = {**KANJI, "meaning": {"cs": "jedna", "de": "eins"}}
        with pytest.raises(InvalidData, match="de is not a configured language"):
            await service.commit([PlannedChange("k1", EntityType.kanji, ChangeOp.create, doc)], message="x", author=None)


async def test_an_entry_cannot_take_a_translations_id(client, reviewer_headers):
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": KANJI}])
    kanji_id = (await _kanji(client))["id"]
    for lang in ("cs", "hr"):  # an existing translation, and one that does not exist yet
        squat = {"op": "create", "entity_type": "kanji", "entity_id": translation_id(kanji_id, lang), "data": kanji_doc("二", "dva")}
        response = await client.post("/proposals", json={"changes": [squat]}, headers=ANON)
        assert response.status_code in (409, 422), (lang, response.text)
    with_hr = {**(await _kanji(client))["data"], "meaning": {"cs": "jedna", "en": "one", "hr": "jedan"}}
    await seed(client, reviewer_headers, [{"op": "update", "entity_type": "kanji", "entity_id": kanji_id, "data": with_hr}])
    assert {t.data["lang"] for t in await _rows(TRANSLATION)} == {"cs", "en", "hr"}, "the Croatian one was not squatted"


def test_language_codes_are_checked(monkeypatch):
    import pytest
    from pydantic import ValidationError

    from kanjibase.core.config import Settings

    monkeypatch.setenv("KANJIBASE_LANGUAGES", '["cs", "en:x"]')
    with pytest.raises(ValidationError, match="invalid language codes"):
        Settings()
    monkeypatch.setenv("KANJIBASE_LANGUAGES", '["cs", "pt-BR"]')
    assert Settings().languages == ["cs", "pt-BR"]
