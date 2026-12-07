"""Each rule: one case that fires, one that does not, and its fix where it has one."""

from __future__ import annotations

import itertools

import pytest
from conftest import kanji_doc, vocab_doc

from kanjibase.checks.engine import Severity, all_rules, compare, run_checks
from kanjibase.checks.rules.vocab import normalise_meaning
from kanjibase.domain.documents import EntityType, validate_document
from kanjibase.domain.state import ContentState, Item, Overlay

_ids = itertools.count()


def item(entity_type: EntityType, data: dict) -> Item:
    return Item(f"{entity_type.value}-{next(_ids)}", entity_type, validate_document(entity_type, data))


def K(char="一", meaning="jedna", **kw) -> Item:
    return item(EntityType.kanji, kanji_doc(char, meaning, **kw))


def V(kanji="一", tango="一<いち>", meaning="jedna", **kw) -> Item:
    return item(EntityType.vocab, vocab_doc(kanji, tango, meaning, **kw))


def C(lessons, name="Course") -> Item:
    return item(EntityType.collection, {"name": name, "lessons": lessons})


def findings(items, reference, rule):
    return run_checks(ContentState(items), reference, rules=[rule]).findings


def test_anchor_only_on_words_without_kanji():
    with pytest.raises(ValueError):
        V("一", "一<いち>", anchor="二")


def test_kana_word_is_not_kanji_absent(reference):
    assert not findings([K(), V(None, "あっさり", anchor="一")], reference, "vocab.kanji_absent")


def test_kanji_absent_offers_anchor_for_kana_word(reference):
    found = findings([K(), V("一", "あっさり")], reference, "vocab.kanji_absent")
    assert found[0].fix.data["kanji"] is None and found[0].fix.data["anchor"] == "一"
    assert findings([K(), V("一", "二<に>")], reference, "vocab.kanji_absent")[0].fix is None


def test_kanji_without_words(reference):
    [f] = findings([K("一"), K("二"), V("一", "一<いち>")], reference, "kanji.no_words")
    assert f.severity is Severity.error and "二" in f.message
    assert not findings([K("二"), V(None, "ふたつ", anchor="二")], reference, "kanji.no_words")


def test_kanji_with_one_word(reference):
    [f] = findings([K("一"), K("二"), V("一", "一<いち>"), V("一", "一<ひと>つ"), V("二", "二<に>")], reference, "kanji.one_word")
    assert f.severity is Severity.warning and "二" in f.message
    assert len(findings([K("二"), V(None, "ふたつ", anchor="二")], reference, "kanji.one_word")) == 1
    assert not findings([K("二")], reference, "kanji.one_word")  # no words: kanji.no_words


def test_kanji_required(reference):
    assert len(findings([V(None, "一<いち>")], reference, "vocab.kanji_required")) == 1
    assert not findings([V(None, "あっさり")], reference, "vocab.kanji_required")


def test_kana_unanchored(reference):
    found = findings([K(), V(None, "あっさり"), V(None, "しっかり", anchor="一")], reference, "vocab.kana_unanchored")
    assert len(found) == 1 and found[0].severity is Severity.info


def test_undefined_anchor_is_an_orphan(reference):
    assert len(findings([V(None, "あっさり", anchor="味")], reference, "vocab.orphan")) == 1


def test_kana_word_twice_is_a_duplicate_whatever_its_anchors(reference):
    found = findings([K(), K("二", "dva"), V(None, "あっさり", anchor="一"), V(None, "あっさり", anchor="二")], reference, "vocab.duplicate")
    assert [f.severity for f in found] == [Severity.error]


def test_every_rule_is_documented():
    rules = all_rules()
    assert len(rules) >= 20
    for r in rules:
        assert r.title and r.description and r.category


# -- formatting -------------------------------------------------------------
def test_capitalized_meaning_with_fix(empty_reference):
    kanji = K(meaning="Jedna")
    [f] = findings([kanji], empty_reference, "text.capitalized")
    assert f.entity_id == kanji.id and f.field == "meaning.cs"
    assert f.fix.data["meaning"]["cs"] == "jedna"
    word = V(meaning="Vlak")
    out = findings([K(), word, V(tango="一<ひと>つ", meaning="Jeden")], empty_reference, "text.capitalized")
    assert len(out) == 2
    f = next(f for f in out if f.entity_id == word.id)
    assert f.field == "meaning.cs" and f.fix.data["meaning"]["cs"] == "vlak"
    assert not findings([K(), V(meaning="vlak")], empty_reference, "text.capitalized")
    # Acronyms are left alone.
    assert not findings([K(), V(meaning="USA"), V(tango="一<ひと>つ", meaning="UK")], empty_reference, "text.capitalized")


def test_capitalized_words_only_when_most_are(empty_reference):
    def words(*meanings):
        return [V(tango=f"一<{'い' * (i + 1)}>", meaning=m) for i, m in enumerate(meanings)]

    # A lone capitalised word is likely a name or a place.
    assert not findings([K(), *words("Tokio")], empty_reference, "text.capitalized")
    assert not findings([K(), *words("Tokio", "jedna")], empty_reference, "text.capitalized")
    assert not findings([K(), *words("Tokio", "Ósaka", "jedna", "první")], empty_reference, "text.capitalized")
    # All, or all but one.
    assert len(findings([K(), *words("Jedna", "První", "jeden")], empty_reference, "text.capitalized")) == 2
    assert len(findings([K(), *words("Jedna", "První", "Jeden")], empty_reference, "text.capitalized")) == 3
    # Counted per kanji.
    other = [V(kanji="二", tango="二<に>", meaning="Dva"), V(kanji="二", tango="二<ふた>つ", meaning="dvě")]
    assert not findings([K(), K(char="二", meaning="dva"), *words("Tokio", "jedna"), *other], empty_reference, "text.capitalized")


def test_whitespace(empty_reference):
    [f] = findings([K(meaning=" jedna  první ")], empty_reference, "text.whitespace")
    assert f.fix.data["meaning"]["cs"] == "jedna první"
    [f] = findings([K(), V(tango="一<いち> 年<ねん>")], empty_reference, "text.whitespace")
    assert f.fix.data["tango"] == "一<いち>年<ねん>"


def test_meaning_missing(empty_reference):
    out = findings([K(meaning=""), V(meaning="")], empty_reference, "text.meaning_missing")
    assert {f.entity_type for f in out} == {EntityType.kanji, EntityType.vocab}
    # Hidden kanji (kanji-) are allowed to have no meaning.
    assert not findings([K(meaning="", significance=1)], empty_reference, "text.meaning_missing")


# -- furigana ---------------------------------------------------------------
def test_furigana_syntax(empty_reference):
    assert findings([K(), V(tango="一<いち")], empty_reference, "furigana.syntax")
    assert not findings([K(), V()], empty_reference, "furigana.syntax")


def test_width_mix_fix(empty_reference):
    [f] = findings([K("大"), V("大", "大<だい＞学＜がく＞")], empty_reference, "furigana.width_mix")
    assert f.fix.data["tango"] == "大<だい>学<がく>"


def test_missing_furigana_filled_from_dictionary(reference):
    [f] = findings([K("先"), V("先", "先生", "učitel")], reference, "furigana.missing")
    assert f.fix.data["tango"] == "先<せん>生<せい>"
    assert not findings([K("先"), V("先", "先<せん>生<せい>", "učitel")], reference, "furigana.missing")


def test_reading_not_kana(empty_reference):
    assert findings([K(), V(tango="一<ichi>")], empty_reference, "furigana.not_kana")


def test_reading_unknown_against_jmdict(reference):
    [f] = findings([K("川"), V("川", "川<かわ>下<した>", "po proudu")], reference, "vocab.reading_unknown")
    assert "かわしも" in f.message and f.fix.data["tango"] == "川<かわ>下<しも>"
    assert not findings([K("川"), V("川", "川<かわ>下<しも>", "po proudu")], reference, "vocab.reading_unknown")


def test_reading_rule_skipped_without_dictionary(empty_reference):
    report = run_checks(ContentState([K(), V()]), empty_reference)
    assert "vocab.reading_unknown" in report.skipped_rules


# -- labels -----------------------------------------------------------------
def test_irregular_group_needs_fukisokuna(empty_reference):
    word = V("大", "<大人><おとな>", "dospělý")
    [f] = findings([K("大"), word], empty_reference, "vocab.irregular_unlabeled")
    assert f.fix.data["labels"] == ["fukisokuna"]
    labelled = V("大", "<大人><おとな>", "dospělý", labels=["fukisokuna"])
    assert not findings([K("大"), labelled], empty_reference, "vocab.irregular_unlabeled")
    noted = V("大", "<大人><おとな>", "dospělý ( ! nepravidelnost)")
    assert not findings([K("大"), noted], empty_reference, "vocab.irregular_unlabeled")


def test_irregular_detected_by_dictionary_even_when_split(reference):
    # The sheet wrote 二<ふつ>日<か>, but JMdict only knows ふつか as a whole-word reading.
    [f] = findings([K("二"), V("二", "二<ふつ>日<か>", "druhého")], reference, "vocab.irregular_unlabeled")
    assert "dictionary" in f.message


def test_unknown_label(empty_reference):
    word = V(labels=["godan", "weird"])
    [f] = findings([K(), word], empty_reference, "vocab.label_unknown")
    assert f.fix.data["labels"] == ["godan"]


# -- structure / duplicates -------------------------------------------------
def test_word_must_contain_its_kanji(empty_reference):
    assert findings([K(), V("一", "二<に>")], empty_reference, "vocab.kanji_absent")


def test_orphan_word(empty_reference):
    assert findings([V("二", "二<に>")], empty_reference, "vocab.orphan")


def test_duplicate_word_same_kanji_is_error_other_kanji_is_info(empty_reference):
    a, b = V("一", "一<いち>月<がつ>", "leden"), V("一", "一<いち>月<がつ>", "leden")
    out = findings([K(), K("月"), a, b], empty_reference, "vocab.duplicate")
    assert [f.severity for f in out] == [Severity.error]
    c = V("月", "一<いち>月<がつ>", "leden")
    out = findings([K(), K("月"), a, c], empty_reference, "vocab.duplicate")
    assert [f.severity for f in out] == [Severity.info]


def test_duplicate_translation(empty_reference):
    densha = V("電", "電<でん>車<しゃ>", "vlak")
    ressha = V("車", "列<れっ>車<しゃ>", "Vlak ")
    out = findings([K("電"), K("車"), densha, ressha], empty_reference, "vocab.duplicate_meaning")
    assert {f.entity_id for f in out} == {densha.id, ressha.id}
    reordered = V("車", "列<れっ>車<しゃ>", "vlak; Vlak")
    assert findings([K("電"), K("車"), densha, reordered], empty_reference, "vocab.duplicate_meaning")
    # Partial overlap or a distinguishing note is not ambiguous.
    noted = V("車", "列<れっ>車<しゃ>", "vlak (dálkový)")
    assert not findings([K("電"), K("車"), densha, noted], empty_reference, "vocab.duplicate_meaning")
    partial = V("車", "列<れっ>車<しゃ>", "vlak; souprava")
    assert not findings([K("電"), K("車"), densha, partial], empty_reference, "vocab.duplicate_meaning")
    same_note = V("電", "電<でん>車<しゃ>", "vlak (dálkový)")
    assert findings([K("電"), K("車"), same_note, noted], empty_reference, "vocab.duplicate_meaning")
    distinct = V("車", "列<れっ>車<しゃ>", "rychlík")
    assert not findings([K("電"), K("車"), densha, distinct], empty_reference, "vocab.duplicate_meaning")


def test_normalise_meaning():
    assert normalise_meaning("Vlak (osobní), vlak / Vlak.") == ("vlak",)
    assert normalise_meaning("leden / január") == ("január", "leden")


def test_duplicate_kanji(empty_reference):
    assert len(findings([K(), K()], empty_reference, "kanji.duplicate")) == 1


# -- kanji readings ---------------------------------------------------------
def test_reading_script_fix(empty_reference):
    [f] = findings([K(onyomi=["いち"], kunyomi=["ひと・つ"])], empty_reference, "kanji.reading_script")
    assert f.fix.data["onyomi"] == [{"text": "イチ", "significance": 0}]


def test_reading_dots(empty_reference):
    assert findings([K(kunyomi=["ひ・と・つ"])], empty_reference, "kanji.reading_dots")


def test_kanji_reading_unknown(reference):
    [f] = findings([K("十", "deset", onyomi=["ジュウ", "ジツ"], kunyomi=["とお"])], reference, "kanji.reading_unknown")
    assert "ジツ" in f.message
    # Stems and ～ suffix markers are accepted.
    assert not findings([K("一", onyomi=["イチ"], kunyomi=["ひと・つ", "ひと～"])], reference, "kanji.reading_unknown")


def test_readings_missing_filled_from_kanjidic(reference):
    [f] = findings([K("日", "slunce", onyomi=[], kunyomi=[])], reference, "kanji.readings_missing")
    assert {"text": "ニチ", "significance": 0} in f.fix.data["onyomi"]


def test_not_a_kanji(empty_reference):
    found = findings([K("あ"), K("A"), K("一"), K("々"), K("〇")], empty_reference, "kanji.not_a_kanji")
    assert sorted(f.key for f in found) == ["A", "あ"]
    assert all(f.severity is Severity.error and f.field == "char" for f in found)


def test_radical_override_and_unknown(reference):
    [f] = findings([K("一", radical=9)], reference, "kanji.radical_override")
    assert f.fix.data["radical"] is None
    assert not findings([K("一")], reference, "kanji.radical_unknown")


# -- collections and assets -------------------------------------------------
def test_collection_rules(empty_reference):
    lessons = [
        {"key": "1", "name": "L1", "order": 1, "kanji": ["一", "二"]},
        {"key": "2", "name": "L2", "order": 1, "kanji": ["一"]},
    ]
    items = [K(), C(lessons)]
    assert findings(items, empty_reference, "collection.unknown_kanji")
    assert findings(items, empty_reference, "collection.repeated_kanji")
    assert findings(items, empty_reference, "collection.duplicate_order")


def test_asset_rules(empty_reference):
    asset = item(
        EntityType.asset,
        {
            "title": "stroke order",
            "file": "a" * 64,
            "mime": "image/png",
            "size": 1,
            "links": [{"entity_type": "kanji", "entity_id": "missing"}],
        },
    )
    assert findings([asset], empty_reference, "asset.license_unknown")
    assert findings([asset], empty_reference, "asset.broken_link")


# -- deltas -----------------------------------------------------------------
def test_compare_reports_introduced_and_resolved(empty_reference):
    kanji = K(meaning="Jedna")
    state = ContentState([kanji, V()])
    before = run_checks(state, empty_reference)
    fixed = state.with_changes([Overlay(kanji.id, EntityType.kanji, {**kanji.data, "meaning": {"cs": "jedna"}})])
    after = run_checks(fixed, empty_reference)
    delta = compare(before, after, {kanji.id})
    assert [f.rule for f in delta.resolved] == ["text.capitalized"]
    assert not delta.introduced


@pytest.mark.parametrize("severity", list(Severity))
def test_report_summary_has_every_severity(empty_reference, severity):
    assert severity.value in run_checks(ContentState([]), empty_reference).summary()


def test_dictionary_fix_never_creates_a_duplicate(reference):
    good = V("三", "三<さん>月<がつ>", "březen")
    typo = V("三", "三<みか>月<づき>", "březen")
    [f] = findings([K("三"), good, typo], reference, "vocab.reading_unknown")
    # さんがつ is taken, so the fix falls back to the other reading...
    assert f.entity_id == typo.id and f.fix.data["tango"] == "三<み>月<つき>"
    # ...and with every reading taken there is no fix, only a hint.
    other = V("三", "三<み>月<つき>", "tři měsíce")
    [f] = findings([K("三"), good, other, typo], reference, "vocab.reading_unknown")
    assert f.fix is None and "duplicate" in f.message
