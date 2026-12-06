"""Automatic fixes: what each rule offers, and the one-click proposal."""

from __future__ import annotations

from conftest import ANON, kanji_doc, seed, vocab_doc
from test_checks import C, K, V, findings, item

from kanjibase.checks.engine import run_checks
from kanjibase.domain.documents import EntityType, validate_document
from kanjibase.domain.state import ContentState, Item


def lessons(*rows):
    return [{"key": k, "name": k.upper(), "order": o, "kanji": list(chars)} for k, o, chars in rows]


def asset(*ids):
    links = [{"entity_type": "vocab", "entity_id": i} for i in ids]
    return item(EntityType.asset, {"title": "a", "file": "f", "mime": "image/png", "size": 1, "links": links})


# -- what the rules offer ---------------------------------------------------
def test_kanji_absent_moves_word_to_its_only_defined_kanji(reference):
    f = findings([K(), K("二", "dva"), V("一", "二<に>")], reference, "vocab.kanji_absent")[0]
    assert f.fix.safe and f.fix.data["kanji"] == "二"
    # Already listed there: moving it would only make a duplicate.
    words = [K(), K("二", "dva"), V("一", "二<に>"), V("二", "二<に>")]
    assert findings(words, reference, "vocab.kanji_absent")[0].fix is None


def test_kanji_required_uses_the_anchor_it_contains(reference):
    f = findings([V(None, "一<いち>", anchor="一")], reference, "vocab.kanji_required")[0]
    assert f.fix.data["kanji"] == "一" and f.fix.data["anchor"] is None
    f = findings([K(), V(None, "一<いち>")], reference, "vocab.kanji_required")[0]
    assert f.fix.data["kanji"] == "一"


def test_orphan_move_is_a_judgement_call(reference):
    f = findings([K(), V("二", "一<いち>二<に>")], reference, "vocab.orphan")[0]
    assert f.fix.data["kanji"] == "一" and not f.fix.safe


def test_exact_duplicate_word_is_deleted(reference):
    keep, copy = V(meaning="jedna, první"), V(meaning="První, jedna ")
    f = findings([K(), keep, copy], reference, "vocab.duplicate")[0]
    assert f.entity_id == copy.id and f.fix.data is None and f.fix.safe


def test_duplicate_with_own_content_is_not_deleted(reference):
    for copy in (V(meaning="jiný význam"), V(meaning="jedna (číslo)"), V(labels=["meishi"])):
        assert findings([K(), V(), copy], reference, "vocab.duplicate")[0].fix is None
    copy = V()
    assert findings([K(), V(), copy, asset(copy.id)], reference, "vocab.duplicate")[0].fix is None


def test_exact_duplicate_kanji_is_deleted(reference):
    assert findings([K(), K()], reference, "kanji.duplicate")[0].fix.data is None
    assert findings([K(), K(meaning="jiná")], reference, "kanji.duplicate")[0].fix is None


def test_dictionary_fix_is_safe_only_when_certain(reference):
    f = findings([K("大", "velký"), V("大", "大<dai>学<がく>")], reference, "furigana.not_kana")[0]
    assert f.fix.data["tango"] == "大<だい>学<がく>" and f.fix.safe
    f = findings([K("大", "velký"), V("大", "大<や>学<がく>")], reference, "vocab.reading_unknown")[0]
    assert not f.fix.safe


def test_broken_markup_is_rebuilt_from_the_dictionary(reference):
    f = findings([K("大", "velký"), V("大", "大<だい>>学<がく>")], reference, "furigana.syntax")[0]
    assert f.fix.data["tango"] == "大<だい>学<がく>"


def test_reading_dots_use_kanjidic(reference):
    f = findings([K("一", kunyomi=["ひ・と・つ"])], reference, "kanji.reading_dots")[0]
    assert f.fix.data["kunyomi"] == [{"text": "ひと・つ", "significance": 0}]
    assert findings([K("一", kunyomi=["あ・い・う"])], reference, "kanji.reading_dots")[0].fix is None


def test_broken_asset_links_are_removed(reference):
    kept = Item("kept", EntityType.kanji, validate_document(EntityType.kanji, kanji_doc()))
    f = findings([kept, asset("gone", "kept")], reference, "asset.broken_link")[0]
    assert [link["entity_id"] for link in f.fix.data["links"]] == ["kept"]


def test_repeated_kanji_fix(reference):
    one = C(lessons(("a", 1, "一二一"), ("b", 2, "三")))
    f = findings([K(), one], reference, "collection.repeated_kanji")[0]
    assert f.fix.safe and f.fix.data["lessons"][0]["kanji"] == ["一", "二"]
    # The later section loses it, whatever order the list is stored in.
    two = C(lessons(("b", 2, "一"), ("a", 1, "一")))
    f = findings([K(), two], reference, "collection.repeated_kanji")[0]
    assert not f.fix.safe and [x["kanji"] for x in f.fix.data["lessons"]] == [[], ["一"]]


def test_duplicate_order_renumbers_only_what_it_must(reference):
    f = findings([C(lessons(("a", 1, ""), ("b", 1, ""), ("c", 5, "")))], reference, "collection.duplicate_order")[0]
    assert [x["order"] for x in f.fix.data["lessons"]] == [1, 2, 5]


def test_duplicate_key_gives_later_section_a_new_key(reference):
    c = C([{"key": "a", "name": "1", "order": 1}, {"key": "a", "name": "2", "order": 2}, {"key": "a-2", "name": "3", "order": 3}])
    f = findings([c], reference, "collection.duplicate_key")[0]
    assert [x["key"] for x in f.fix.data["lessons"]] == ["a", "a-3", "a-2"]


def test_slug_fixes_keep_existing_links(reference):
    a = Item("a", EntityType.collection, validate_document(EntityType.collection, {"name": "A", "slug": "x"}))
    b = Item("b", EntityType.collection, validate_document(EntityType.collection, {"name": "B", "slug": "x"}))
    found = {f.entity_id: f for f in findings([a, b], reference, "collection.duplicate_slug")}
    assert found["a"].fix is None and found["b"].fix.data["slug"] == "x-2"

    f = findings([C([{"key": "a", "name": "A", "slug": "pdf"}])], reference, "collection.section_slug")[0]
    assert f.fix.data["lessons"][0]["slug"] == "pdf-2"


def test_every_fix_is_a_valid_document(reference):
    items = [K(), K(), V("二", "二<に>"), C(lessons(("a", 1, "一"), ("a", 1, "一一")))]
    for f in run_checks(ContentState(items), reference).findings:
        if f.fix and f.fix.data is not None:
            validate_document(f.fix.entity_type, f.fix.data)


# -- one click --------------------------------------------------------------
async def test_autofix_proposes_safe_fixes_once(client, reviewer_headers):
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
            {"op": "create", "entity_type": "kanji", "data": kanji_doc("二", "dva", radical=1)},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc(meaning="jedna ")},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc(meaning="jedna")},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc(tango="一<ひと>つ", meaning="kus  věc")},
        ],
    )
    health = (await client.get("/checks/health")).json()
    override = next(f for f in health["findings"] if f["rule"] == "kanji.radical_override")
    assert override["fix"]["safe"] is False and override["proposal"] is None

    r = await client.post("/checks/autofix", json={"rule": "text.whitespace"}, headers=ANON)
    assert r.status_code == 201, r.text
    assert r.json()["source"] == "autofix" and r.json()["counts"]["update"] == 2

    # Those entries now wait for review: shown as such, and not proposed twice.
    health = (await client.get("/checks/health")).json()
    spaces = [f for f in health["findings"] if f["rule"] == "text.whitespace"]
    assert len(spaces) == 2 and all(f["proposal"] == r.json()["id"] for f in spaces)
    assert (await client.post("/checks/autofix", json={"rule": "text.whitespace"}, headers=ANON)).status_code == 404
    await client.post(f"/proposals/{r.json()['id']}/merge", json={}, headers=reviewer_headers)

    # The rest goes in one click, a delete included; the radical stays a person's call.
    r = await client.post("/checks/autofix", json={}, headers=ANON)
    assert r.status_code == 201, r.text
    # Updates: the source tags (tags.missing) of 一, 二 and the words.
    assert r.json()["counts"]["create"] == 0 and r.json()["counts"]["delete"] == 1
    assert (await client.post(f"/proposals/{r.json()['id']}/merge", json={}, headers=reviewer_headers)).status_code == 200
    rules = {f["rule"] for f in (await client.get("/checks/health")).json()["findings"]}
    assert "kanji.radical_override" in rules and "vocab.duplicate" not in rules


async def test_later_fix_passes_respect_suppressions(client, reviewer_headers):
    doc = {**kanji_doc(), "meaning": {"cs": "Jedna", "en": "One"}}
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": doc}])
    capital = [f for f in (await client.get("/checks/health")).json()["findings"] if f["rule"] == "text.capitalized"]
    keep = next(f for f in capital if "One" in f["message"])
    await client.post("/checks/suppressions", json={"finding_id": keep["id"]}, headers=reviewer_headers)

    r = await client.post("/checks/autofix", json={}, headers=ANON)
    assert r.status_code == 201, r.text
    await client.post(f"/proposals/{r.json()['id']}/merge", json={}, headers=reviewer_headers)
    health = (await client.get("/checks/health")).json()
    assert health["suppressed"] == 1 and not [f for f in health["findings"] if f["rule"] == "text.capitalized"]
