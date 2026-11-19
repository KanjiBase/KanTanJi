"""Generators: selection rules, file formats, and the job API."""

from __future__ import annotations

import json

import pytest
from conftest import DATA_DIR, kanji_doc, seed, vocab_doc
from test_checks import C, K, V

from kanjibase.domain.state import ContentState
from kanjibase.generators import json_deck, sheet
from kanjibase.generators.material import Format, FuriganaMode, GenerateOptions, KanaPlacement, Selection, build_material



def kana_course():
    collection = C([{"key": "1", "name": "L1", "order": 1, "kanji": ["一"]}])
    items = [
        K("一"),
        K("二", "dva"),  # not in the course
        V("一", "一<いち>", "jedna"),
        V(None, "あっさり", "lehce", anchor="一"),
        V(None, "さっぱり", "svěže", anchor="二"),
        V(None, "しっかり", "pevně"),
        V(None, "ゆっくり", "pomalu", significance=2),
    ]
    return ContentState([*items, collection]), collection.id


def test_anchored_kana_word_follows_its_kanji():
    state, cid = kana_course()
    material = build_material(state, options(cid))
    assert [k.char for k in material.kanji] == ["一"]
    levels = {w.data["tango"]: w.significance for w in material.kanji[0].words}
    assert levels == {"一<いち>": 0, "あっさり": 0}


@pytest.mark.parametrize("placement, index", [(KanaPlacement.first, 0), (KanaPlacement.last, -1)])
def test_kana_block_gathers_every_kana_word(placement, index):
    state, cid = kana_course()
    material = build_material(state, options(cid, kana=placement))
    block = material.kanji[index]
    assert block.kana_block and block.char == "かな" and len(material.real_kanji) == 1
    assert {w.data["tango"] for w in block.words} == {"あっさり", "さっぱり", "しっかり", "ゆっくり"}
    assert [w.data["tango"] for w in material.real_kanji[0].words] == ["一<いち>"]


def test_kana_block_respects_options():
    state, cid = kana_course()
    capped = build_material(state, options(cid, kana=KanaPlacement.first, max_significance=1))
    assert "ゆっくり" not in {w.data["tango"] for w in capped.kanji[0].words}
    assert len(build_material(state, options(cid, kana=KanaPlacement.first, include_vocab=False)).kanji) == 1
    no_kana = GenerateOptions(format=Format.json, kana=KanaPlacement.last, selection=Selection(kanji=["一"]))
    assert not build_material(ContentState([K("一")]), no_kana).kanji[-1].kana_block


def test_kana_block_in_outputs():
    from app.services.deck_io import parse_deck_document
    from kanjibase.generators.anki import CardBuilder

    state, cid = kana_course()
    material = build_material(state, options(cid, kana=KanaPlacement.first))
    deck = json.loads(json_deck.render(material))
    assert parse_deck_document(deck, slug="kana").entries[0].character == "かな"
    html = sheet.render_html(material)
    assert "no-kanji" in html and html.count("no-kanji\"") == 1 and "1 kanji" in html
    rows = CardBuilder(material, DATA_DIR).rows()
    assert len(rows) == (1 + 1 + 4) * 2  # 一's card and word plus four kana words, each reversed


def course():
    lessons = [
        {"key": "1", "name": "L1", "order": 1, "kanji": ["一", "二"]},
        {"key": "2", "name": "L2", "order": 2, "kanji": ["三"]},
    ]
    items = [
        K("一"),
        K("二", "dva"),
        K("三", "tři"),
        K("犬", "pes", significance=1),  # hidden kanji
        V("一", "一<いち>", "jedna"),
        V("一", "一<いち>二<に>", "jedna dva"),  # 二 later in the same lesson
        V("一", "一<いち>三<さん>", "jedna tři"),  # 三 in a later lesson
        V("一", "一<いち>万<まん>", "deset tisíc"),  # 万 not in the course
        V("二", "二<に>", "dva", significance=1),  # manual dash
    ]
    collection = C(lessons)
    return ContentState([*items, collection]), collection.id


def options(collection_id, **kw):
    return GenerateOptions(format=kw.pop("format", Format.json), selection=Selection(collection_id=collection_id, **kw.pop("selection", {})), **kw)


def test_word_importance_follows_lesson_order():
    state, cid = course()
    material = build_material(state, options(cid))
    first = material.kanji[0]
    levels = {w.data["tango"]: w.significance for w in first.words}
    assert levels == {"一<いち>": 0, "一<いち>二<に>": 1, "一<いち>三<さん>": 2, "一<いち>万<まん>": 2}
    assert material.kanji[1].words[0].significance == 1  # manual dash only


def test_cut_off_lessons_and_hidden_kanji():
    state, cid = course()
    material = build_material(state, options(cid, max_significance=0))
    assert [w.data["tango"] for w in material.kanji[0].words] == ["一<いち>"]
    assert [k.char for k in material.kanji] == ["一", "二", "三"]
    only_second = build_material(state, options(cid, selection={"lesson_keys": ["2"]}))
    assert [k.char for k in only_second.kanji] == ["三"] and only_second.title.endswith("L2")
    picked = build_material(state, GenerateOptions(format=Format.json, selection=Selection(kanji=["二", "犬", "龍"])))
    assert [k.char for k in picked.kanji] == ["二"] and picked.missing == ["龍"]


def test_selection_requires_something():
    with pytest.raises(ValueError):
        Selection()


def test_json_deck_matches_mobile_app_format():
    state, cid = course()
    deck = json.loads(json_deck.render(build_material(state, options(cid))))
    # The mobile app's deck format (its personal-deck import); the app's own
    # parser must accept what this generator writes.
    from app.services.deck_io import parse_deck_document

    assert set(deck[0]) == {"kanji", "kunyomi", "onyomi", "vocab"}
    assert set(deck[0]["vocab"][0]) == {"tango", "imi"}
    parsed = parse_deck_document(deck, slug="from-kanjibase")
    assert parsed.entries[0].character == "一" and parsed.entries[0].vocab[0].tango_raw == "一<いち>"
    assert deck[0]["kunyomi"] == "ひと・つ" and deck[0]["vocab"][0] == {"tango": "一<いち>", "imi": "jedna"}


def test_html_sheet_furigana_modes():
    state, cid = course()
    shown = sheet.render_html(build_material(state, options(cid, furigana=FuriganaMode.show)))
    assert "<ruby>一<rt>いち</rt></ruby>" in shown and "hidden-rt" not in shown.split("<body")[1].split(">")[0]
    hidden = sheet.render_html(build_material(state, options(cid, furigana=FuriganaMode.hide)))
    assert 'class="hidden-rt"' in hidden and "classList.toggle" in hidden
    paper = sheet.render_html(build_material(state, options(cid, furigana=FuriganaMode.hide)), paper=True)
    assert "<ruby>" not in paper
    plain = sheet.render_html(build_material(state, options(cid, furigana=FuriganaMode.none)))
    assert "<ruby>" not in plain and "EDRDG" in plain


def test_anki_package_keeps_legacy_ids(tmp_path):
    pytest.importorskip("anki")
    from kanjibase.generators import anki

    state, cid = course()
    out = tmp_path / "deck.apkg"
    data_dir = DATA_DIR
    count = anki.render(build_material(state, options(cid, format=Format.anki)), data_dir, out)
    # 3 kanji + 5 words, each forward and reverse
    assert count == 16
    # Import the package into a fresh collection, as a user would.
    from anki.collection import Collection, ImportAnkiPackageOptions, ImportAnkiPackageRequest

    collection = Collection(str(tmp_path / "user.anki2"))
    try:
        collection.import_anki_package(ImportAnkiPackageRequest(package_path=str(out), options=ImportAnkiPackageOptions()))
        guids = {collection.get_note(nid).guid for nid in collection.find_notes("")}
        model = collection.models.get(anki.MODEL_ID)
        tags = set(collection.tags.all())
    finally:
        collection.close()
    assert {"一kanji", "一kanji-rev", "一.一tango", "一.一tango-rev"} <= guids
    assert model is not None and [f["name"] for f in model["flds"]] == ["UID", "Q", "A"]
    assert {"KanTanJi_Kanji", "KanTanJi_Tango", "KanTanJi_Learn_Now", "KanTanJi_Learn_Future"} <= tags


def test_anki_rows_and_options():
    from kanjibase.generators.anki import CardBuilder

    state, cid = course()
    data_dir = DATA_DIR
    rows = CardBuilder(build_material(state, options(cid, format=Format.anki)), data_dir).rows()
    guids = [r[2] for r in rows]
    # Old order: per kanji, the forward cards first, then the reverse cards.
    assert guids[:2] == ["一kanji", "一.一tango"] and "一kanji-rev" in guids
    tags = {r[2]: r[4] for r in rows}
    assert tags["一.一二tango"] == 1 and tags["一.一三tango"] == 2

    lean = CardBuilder(
        build_material(state, options(cid, format=Format.anki, reverse_cards=False, include_kanji=False, furigana=FuriganaMode.none)),
        data_dir,
    )
    lean_rows = lean.rows()
    assert all(not r[2].endswith("-rev") and r[3] == "tango" for r in lean_rows)
    assert "<ruby>" not in lean_rows[0][0]
    front, _ = lean.templates()
    assert "HanziWriter" in front  # stroke order still on by default


def test_kanji_cards_carry_bundled_stroke_data():
    from kanjibase.generators.anki import CardBuilder

    state, cid = course()
    rows = CardBuilder(build_material(state, options(cid, format=Format.anki)), DATA_DIR).rows()
    front = next(r[0] for r in rows if r[2] == "一kanji")
    assert '"strokes"' in front and "hw-data" in front


def test_pdf_render():
    pytest.importorskip("weasyprint", exc_type=OSError)
    state, cid = course()
    pdf = sheet.render_pdf(build_material(state, options(cid, format=Format.pdf)))
    assert pdf.startswith(b"%PDF")


# -- API --------------------------------------------------------------------
async def _course_via_api(client, reviewer_headers) -> str:
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
            {"op": "create", "entity_type": "kanji", "data": kanji_doc("二", "dva", onyomi=["ニ"], kunyomi=["ふた"])},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc()},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc("二", "二<に>", "dva")},
            {
                "op": "create",
                "entity_type": "collection",
                "data": {"name": "Course", "lessons": [{"key": "1", "name": "L1", "order": 1, "kanji": ["一", "二"]}]},
            },
        ],
    )
    return (await client.get("/entities", params={"type": "collection"})).json()["items"][0]["id"]


async def test_generate_job_is_cached_and_downloadable(client, reviewer_headers):
    cid = await _course_via_api(client, reviewer_headers)
    body = {"options": {"format": "json", "selection": {"collection_id": cid}}}
    preview = (await client.post("/generate/preview", json=body)).json()
    assert preview["kanji"] == ["一", "二"] and preview["word_count"] == 2

    job = (await client.post("/generate", json=body)).json()
    status = (await client.get(f"/jobs/{job['id']}")).json()
    assert status["status"] == "done", status
    assert status["info"] == {"kanji": 2, "words": 2}
    file = await client.get(status["download"].removeprefix("/api/v1"))
    assert file.status_code == 200 and json.loads(file.content)[1]["kanji"] == "二"

    again = (await client.post("/generate", json=body)).json()
    assert again["id"] == job["id"]


async def test_failed_job_reports_reason(client, reviewer_headers):
    await _course_via_api(client, reviewer_headers)
    body = {"options": {"format": "html", "selection": {"kanji": ["龍"]}}}
    job = (await client.post("/generate", json=body)).json()
    status = (await client.get(f"/jobs/{job['id']}")).json()
    assert status["status"] == "failed" and "no publishable kanji" in status["error"]


async def test_catalog_release_and_mobile_deck(client, reviewer_headers, admin_headers):
    cid = await _course_via_api(client, reviewer_headers)
    catalogue = (await client.get("/catalog")).json()
    assert catalogue["release"] is None and catalogue["collections"][0]["kanji_count"] == 2
    assert (await client.post("/releases", json={"tag": "2026.10"}, headers=admin_headers)).status_code == 201

    # Data changed after the release; the catalogue still serves the release.
    kanji = (await client.get("/kanji/一")).json()["kanji"]
    await seed(
        client,
        reviewer_headers,
        [{"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": {**kanji["data"], "meaning": {"cs": "JEDNA"}}}],
    )
    catalogue = (await client.get("/catalog")).json()
    assert catalogue["revision_id"] < (await client.get("/stats")).json()["head_revision"]

    deck = (await client.get(f"/catalog/decks/{cid}/1.json")).json()
    assert deck[0]["kanji"] == "一" and deck[0]["vocab"][0]["imi"] == "jedna"


async def test_app_library_document(client, reviewer_headers, admin_headers):
    """The course document the KanTanJi app syncs its library from."""
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "kanji", "data": kanji_doc(meaning="jedna") | {"tags": ["wk:1", "jlpt:N5"]}},
            {"op": "create", "entity_type": "kanji", "data": kanji_doc("二", "dva", onyomi=["ニ"], kunyomi=["ふた"])},
            {"op": "create", "entity_type": "kanji", "data": kanji_doc("三", "tři", onyomi=["サン"], kunyomi=["みっ・つ"])},
            {
                "op": "create",
                "entity_type": "vocab",
                "data": vocab_doc(meaning="jedna") | {"meaning": {"cs": "jedna", "en": "one"}, "tags": ["numbers", "genki:L01"]},
            },
            {"op": "create", "entity_type": "vocab", "data": vocab_doc("一", "一<いち>三<さん>", "jedna tři")},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc("二", "二<に>", "dva")},
            {
                "op": "create",
                "entity_type": "collection",
                "data": {
                    "name": "Course",
                    "lessons": [
                        {"key": "1", "name": "L1", "order": 1, "kanji": ["一", "二"]},
                        {"key": "2", "name": "L2", "order": 2, "kanji": ["三"]},
                        {"key": "x", "name": "Hidden", "order": 3, "kanji": ["三"], "hidden": True},
                    ],
                },
            },
        ],
    )
    cid = (await client.get("/entities", params={"type": "collection"})).json()["items"][0]["id"]
    assert (await client.post("/releases", json={"tag": "2026.11"}, headers=admin_headers)).status_code == 201

    response = await client.get(f"/catalog/collections/{cid}/app.json")
    assert response.status_code == 200
    doc = response.json()
    assert doc["release"] == "2026.11" and doc["collection"]["name"] == "Course"
    assert [lesson["key"] for lesson in doc["lessons"]] == ["1", "2"], "hidden lessons are not published"
    by_char = {k["char"]: k for k in doc["kanji"]}
    assert by_char["一"]["lesson"] == "1" and by_char["三"]["lesson"] == "2"
    words = {w["tango"]: w for w in by_char["一"]["words"]}
    # Every language's meaning, and the stable id the app keys its rows on.
    assert words["一<いち>"]["meaning"] == {"cs": "jedna", "en": "one"} and words["一<いち>"]["id"]
    # Importance comes from the course order: 三 is taught in a later lesson.
    assert words["一<いち>"]["level"] == 0 and words["一<いち>三<さん>"]["level"] == 2
    # Tags travel with kanji and words, normalised (list tags first, in order).
    assert by_char["一"]["tags"] == ["jlpt:N5", "wk:1"] and by_char["二"]["tags"] == []
    assert words["一<いち>"]["tags"] == ["genki:L01", "numbers"] and words["一<いち>三<さん>"]["tags"] == []

    # Unchanged since the copy the app holds: an empty 304.
    etag = response.headers["etag"]
    again = await client.get(f"/catalog/collections/{cid}/app.json", headers={"If-None-Match": etag})
    assert again.status_code == 304

    # Edits after the release do not reach the app until the next release.
    kanji = (await client.get("/kanji/一")).json()["kanji"]
    await seed(
        client,
        reviewer_headers,
        [{"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": {**kanji["data"], "meaning": {"cs": "JEDNA"}}}],
    )
    still = (await client.get(f"/catalog/collections/{cid}/app.json")).json()
    assert {k["char"]: k for k in still["kanji"]}["一"]["meaning"] == {"cs": "jedna"}

    assert (await client.get("/catalog/collections/no-such-course/app.json")).status_code == 404


async def test_export(client, reviewer_headers):
    await _course_via_api(client, reviewer_headers)
    dump = (await client.get("/export")).json()
    assert len(dump["kanji"]) == 2 and len(dump["vocab"]) == 2 and dump["revision_id"] == 1


async def test_guests_cannot_build_huge_packs(client, settings, monkeypatch, reviewer_headers, contributor_headers):
    cid = await _course_via_api(client, reviewer_headers)
    monkeypatch.setattr(settings, "anonymous_pdf_kanji", 1)
    body = {"options": {"format": "pdf", "selection": {"collection_id": cid}}}
    assert (await client.post("/generate/preview", json=body)).json()["max_kanji"] == 1
    r = await client.post("/generate", json=body)
    assert r.status_code == 403 and "at most 1 kanji" in r.json()["detail"]
    # Other formats have their own cap; accounts have none.
    assert (await client.post("/generate/preview", json={**body, "options": {**body["options"], "format": "json"}})).json()["max_kanji"] == settings.anonymous_pack_kanji
    assert (await client.post("/generate/preview", json=body, headers=contributor_headers)).json()["max_kanji"] is None


async def test_build_budget_charges_fresh_builds_only(client, settings, monkeypatch, reviewer_headers):
    cid = await _course_via_api(client, reviewer_headers)
    monkeypatch.setattr(settings, "anonymous_build_points_per_hour", 2)
    pack = lambda **o: {"options": {"format": "json", "selection": {"collection_id": cid}, **o}}  # noqa: E731
    assert (await client.post("/generate", json=pack())).status_code == 202
    # The same pack again is cached: free.
    assert (await client.post("/generate", json=pack())).status_code == 202
    assert (await client.post("/generate", json=pack(columns=2))).status_code == 202
    r = await client.post("/generate", json=pack(include_notes=False))
    assert r.status_code == 429
    # Reviewers are not limited.
    assert (await client.post("/generate", json=pack(include_notes=False), headers=reviewer_headers)).status_code == 202
