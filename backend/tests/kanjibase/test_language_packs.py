"""Packs are in one language: what has no text in it is not in the pack, and
nothing is borrowed from another language."""

from __future__ import annotations

import json

import pytest
from conftest import ANON, DATA_DIR
from test_generators import _course_via_api
from test_translation_workflow import _text

from kanjibase.core.config import Settings
from kanjibase.domain.documents import EntityType
from kanjibase.domain.state import ContentState, Item
from kanjibase.external.reference import load_radicals
from kanjibase.generators import json_deck, kanji_page, sheet
from kanjibase.generators.material import Format, GenerateOptions, Selection, build_material

LESSONS = [{"key": "1", "name": "", "order": 1, "kanji": ["一", "二"]}]


def _hr_state() -> tuple[ContentState, str]:
    """A course as loaded for Croatian: 二 and one word have no Croatian meaning."""
    items = [
        Item("k1", EntityType.kanji, {"char": "一", "meaning": {"cs": "jedna", "hr": "jedan"}, "notes": [
            {"label": "", "text": "broj"}, {"label": "", "text": ""}]}),
        Item("k2", EntityType.kanji, {"char": "二", "meaning": {"cs": "dva"}}),
        Item("w1", EntityType.vocab, {"kanji": "一", "tango": "一<いち>", "meaning": {"cs": "jedna", "hr": "jedan"}}),
        Item("w2", EntityType.vocab, {"kanji": "一", "tango": "一<ひと>つ", "meaning": {"cs": "jedna věc"}}),
        Item("c1", EntityType.collection, {"name": "Tečaj", "lessons": LESSONS}),
    ]
    return ContentState(items, language="hr"), "c1"


def _options(cid: str, language: str = "hr", **kw) -> GenerateOptions:
    return GenerateOptions(format=Format.json, selection=Selection(collection_id=cid), language=language, **kw)


def test_a_pack_holds_only_what_has_text_in_its_language():
    state, cid = _hr_state()
    material = build_material(state, _options(cid))
    assert [k.char for k in material.kanji] == ["一"]
    [entry] = material.kanji
    assert [w.data["tango"] for w in entry.words] == ["一<いち>"]
    assert [material.meaning(w.data) for w in entry.words] == ["jedan"]
    # A note without Croatian text is left out, not shown empty or in Czech.
    assert entry.data["notes"] == [{"label": "", "text": "broj"}]
    # The lesson has no Croatian name: no lesson label rather than a Czech one.
    assert entry.lesson is None and material.title == "Tečaj"
    assert json.loads(json_deck.render(material)) == [
        {"kanji": "一", "kunyomi": "", "onyomi": "", "vocab": [{"tango": "一<いち>", "imi": "jedan"}]}
    ]


def test_an_ordering_without_a_name_in_the_language_has_no_pack():
    state, cid = _hr_state()
    nameless = ContentState(
        [i if i.id != cid else Item(cid, i.type, {**i.data, "name": ""}) for i in state], language="hr"
    )
    with pytest.raises(ValueError, match="no name in hr"):
        build_material(nameless, _options(cid))


def test_content_loaded_in_another_language_is_refused():
    state, cid = _hr_state()
    with pytest.raises(ValueError, match="loaded in hr"):
        build_material(state, _options(cid, language="cs"))


def test_the_library_keeps_every_language():
    state, cid = _hr_state()
    material = build_material(state, _options(cid, max_significance=9), every_language=True)
    assert [k.char for k in material.kanji] == ["一", "二"]
    assert len(material.kanji[0].words) == 2


def test_radical_meaning_is_never_borrowed():
    state, cid = _hr_state()
    material = build_material(state, _options(cid))
    entry, text = material.kanji[0], kanji_page.STRINGS["hr"]
    czech_only = kanji_page._radical(entry, material, text, _Reference({"cs": "jedna"}))
    assert "jedna" not in czech_only and "一" in czech_only
    assert "jedan" in kanji_page._radical(entry, material, text, _Reference({"cs": "jedna", "hr": "jedan"}))


class _Reference:
    def __init__(self, meaning: dict) -> None:
        self.radical = {"radical": "一", "meaning": meaning}

    def radical_of(self, char, override):
        return self.radical


def test_every_configured_language_has_the_packs_fixed_texts():
    generators = json.loads((DATA_DIR / "i18n" / "generators.json").read_text(encoding="utf-8"))
    radicals = load_radicals(DATA_DIR / "radicals", "cs")
    for language in Settings().languages:
        assert set(kanji_page.STRINGS[language]) == set(kanji_page.STRINGS["en"]), language
        assert set(sheet.BAND_LABELS[language]) == set(sheet.BAND_LABELS["en"]), language
        for table in ("anki", "utils_html"):
            assert set(generators[language][table]) == set(generators["en"][table]), (language, table)
        assert all(radical["meaning"].get(language) for radical in radicals.values()), language


async def test_a_pack_in_croatian_through_the_api(client, reviewer_headers):
    cid = await _course_via_api(client, reviewer_headers)
    body = {"options": {"format": "json", "selection": {"collection_id": cid}, "language": "hr"}}
    # No Croatian name for the course yet: there is no Croatian pack.
    response = await client.post("/generate/preview", json=body)
    assert response.status_code == 422 and "no name in hr" in response.text

    kanji = (await client.get("/kanji/一")).json()
    word = kanji["vocab"][0]
    texts = [
        {"target_type": "collection", "target_id": cid, "lang": "hr", "name": "Tečaj"},
        {"target_type": "kanji", "target_id": kanji["kanji"]["id"], "lang": "hr", "meaning": "jedan"},
        {"target_type": "vocab", "target_id": word["id"], "lang": "hr", "meaning": "jedan"},
    ]
    proposal = await client.post("/proposals", json={"changes": [_text("create", t) for t in texts]}, headers=ANON)
    assert proposal.status_code == 201, proposal.text
    merged = await client.post(f"/proposals/{proposal.json()['id']}/merge", json={}, headers=reviewer_headers)
    assert merged.status_code == 200, merged.text

    preview = (await client.post("/generate/preview", json=body)).json()
    assert preview["title"] == "Tečaj" and preview["kanji"] == ["一"] and preview["word_count"] == 1
    czech = (await client.post("/generate/preview", json={**body, "options": {**body["options"], "language": "cs"}})).json()
    assert czech["title"] == "Course" and czech["kanji"] == ["一", "二"]

    unknown = {**body, "options": {**body["options"], "language": "de"}}
    assert (await client.post("/generate/preview", json=unknown)).status_code == 422
    assert (await client.post("/generate", json=unknown)).status_code == 422
