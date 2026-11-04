from conftest import load_fixture

from kanjibase.domain.documents import EntityType, validate_document
from kanjibase.domain.state import ContentState, Item
from kanjibase.importers.planner import Planner
from kanjibase.importers.sheet_rows import parse_sheets, split_example
from kanjibase.importers.sources import read_csv


def test_real_sheet_fixture_parses_cleanly():
    parsed = parse_sheets({"real": load_fixture("real-set-test-data.json")})
    assert "一" in parsed.kanji and parsed.kanji["一"]["meaning"] == {"cs": "jedna, první"}
    assert parsed.kanji["一"]["kunyomi"] == [{"text": "ひと・つ", "significance": 0}]
    words = [v for v in parsed.vocab if v["kanji"] == "一"]
    assert [w["tango"] for w in words][:2] == ["一<いち>", "一<いち>年<ねん>生<せい>"]
    assert [w["position"] for w in words] == list(range(len(words)))
    # Every parsed document is valid content.
    for doc in parsed.kanji.values():
        validate_document("kanji", doc)
    for doc in parsed.vocab:
        validate_document("vocab", doc)
    assert not [i for i in parsed.issues if i.severity == "error"]


def test_keys_dashes_markdown_and_labels():
    parsed = parse_sheets(
        {
            "s": [
                ["$Kanji", "大", "imi", "velký", "onyomi", "ダイ、タイ", "kunyomi", "おお.きい", "[md]note", "**x**"],
                ["kanji", "大", "tango--", "大<だい>学<がく>", "imi", "univerzita", "raberu", "meishi", "raberu", "bogus"],
                ["kanji-", "犬", "imi", "pes"],
            ]
        }
    )
    big = parsed.kanji["大"]
    assert [r["text"] for r in big["onyomi"]] == ["ダイ", "タイ"] and big["kunyomi"] == [{"text": "おお・きい", "significance": 0}]
    assert big["notes"] == [{"label": "note", "text": "**x**", "format": "markdown", "significance": 0}]
    word = parsed.vocab[0]
    assert word["significance"] == 2 and word["labels"] == ["meishi"]
    assert word["anki_guid"] == "大.大学tango"
    assert parsed.kanji["犬"]["significance"] == 1
    assert any("bogus" in i.message for i in parsed.issues)
    assert {"label": "raberu", "text": "bogus", "format": "plain", "significance": 0} in word["notes"]


def test_minor_readings_and_notes_keep_their_importance():
    parsed = parse_sheets(
        {
            "s": [
                ["kanji", "百", "imi", "sto", "onyomi", "ヒャク", "onyomi-", "ビャク、ピャク", "kunyomi--", "もも", "備考-", "a<br>b"],
            ]
        }
    )
    hundred = parsed.kanji["百"]
    assert hundred["onyomi"] == [
        {"text": "ヒャク", "significance": 0},
        {"text": "ビャク", "significance": 1},
        {"text": "ピャク", "significance": 1},
    ]
    assert hundred["kunyomi"] == [{"text": "もも", "significance": 2}]
    assert hundred["notes"] == [{"label": "備考", "text": "a\nb", "format": "plain", "significance": 1}]
    validate_document("kanji", hundred)


def test_stray_cells_do_not_lose_the_row():
    parsed = parse_sheets(
        {
            "s": [
                # a note written in one cell, without a label
                ["kanji", "刀", "imi", "meč", "onyomi", "トウ", "Podobný se 力."],
                # a key without a value, at the end and in the middle
                ["kanji", "刀", "tango", "刀<かたな>", "imi", "meč", "tsukaikata", "刀<かたな>だ。Je to meč.", "tsukaikata"],
                ["kanji", "例", "tango", "例<たと>える", "imi", "přirovnat", "raberu", "raberu", "ichidan"],
                # an empty meaning
                ["kanji", "積", "imi", "", "onyomi", "セキ"],
                # the same note label twice
                ["kanji", "丸", "tango", "丸<まる>", "imi", "kruh", "備考", "a", "備考", "b"],
            ]
        }
    )
    assert parsed.kanji["刀"]["meaning"] == {"cs": "meč"}
    assert parsed.kanji["刀"]["notes"] == [{"label": "", "text": "Podobný se 力.", "format": "plain", "significance": 0}]
    words = {w["tango"]: w for w in parsed.vocab}
    assert len(words["刀<かたな>"]["examples"]) == 1
    assert words["例<たと>える"]["labels"] == ["ichidan"]
    assert "積" in parsed.defined_kanji and parsed.kanji["積"]["onyomi"] == [{"text": "セキ", "significance": 0}]
    assert [n["text"] for n in words["丸<まる>"]["notes"]] == ["a", "b"]
    assert not [i for i in parsed.issues if i.severity == "error"]
    messages = " | ".join(i.message for i in parsed.issues)
    assert "'tsukaikata' has no value" in messages and "'raberu' has no value" in messages
    assert "Kanji 積 has no meaning" in messages


def test_legacy_plain_readings_still_validate():
    doc = validate_document("kanji", {"char": "一", "onyomi": ["イチ"], "kunyomi": ["ひと・つ"]})
    assert doc["onyomi"] == [{"text": "イチ", "significance": 0}]
    assert doc["kunyomi"] == [{"text": "ひと・つ", "significance": 0}]


def test_words_without_kanji():
    parsed = parse_sheets(
        {
            "s": [
                ["kanji", "味", "imi", "chuť"],
                ["tango", "しっかり", "imi", "pevně"],
                ["anchor", "味", "tango", "あっさり", "imi", "lehce"],
                ["kanji", "味", "tango", "さっぱり", "imi", "svěže"],
                ["kanji", "味", "anchor", "味", "tango", "ゆっくり", "imi", "x"],
                ["tango", "味<あじ>", "imi", "chuť"],
            ]
        }
    )
    assert [(v["kanji"], v["anchor"], v["tango"]) for v in parsed.vocab] == [
        (None, None, "しっかり"),
        (None, "味", "あっさり"),
        ("味", None, "さっぱり"),  # taken as written: kana under a kanji key is for the checks to flag
    ]
    assert parsed.vocab[1]["anki_guid"] == ".あっさりtango"
    assert parsed.vocab[2]["anki_guid"] == "味.さっぱりtango"
    assert parsed.vocab[1]["notes"] == []
    for doc in parsed.vocab:
        validate_document("vocab", doc)
    errors = [i.message for i in parsed.issues if i.severity == "error"]
    assert len(errors) == 2 and "not both" in errors[0]


def _plan(sheet, items, mode):
    state = ContentState(items)
    planner = Planner(state, language="cs", mode=mode)
    parsed = parse_sheets({"s": sheet})
    planner.kanji(parsed)
    planner.vocab(parsed)
    return planner.plan


def _word(entity_id, kanji, anchor, tango):
    data = validate_document("vocab", {"kanji": kanji, "anchor": anchor, "tango": tango, "meaning": {"cs": "x"}, "anki_guid": "guid"})
    return Item(entity_id, EntityType.vocab, data)


def _kanji(entity_id, char):
    return Item(entity_id, EntityType.kanji, validate_document("kanji", {"char": char, "meaning": {"cs": "x"}}))


def test_moving_an_anchor_updates_the_word():
    items = [_kanji("k1", "味"), _kanji("k2", "薄"), _word("w1", None, "味", "あっさり")]
    sheet = [["kanji", "薄", "imi", "x"], ["anchor", "薄", "tango", "あっさり", "imi", "x"]]
    plan = _plan(sheet, items, "mirror")
    words = [c for c in plan.changes if c.entity_type is EntityType.vocab]
    assert [(c.op.value, c.entity_id) for c in words] == [("update", "w1")]
    assert words[0].data["anchor"] == "薄" and words[0].data["anki_guid"] == "guid"


def test_anchor_row_converts_a_kana_word_listed_under_a_kanji():
    items = [_kanji("k1", "味"), _word("w1", "味", None, "あっさり")]
    plan = _plan([["anchor", "味", "tango", "あっさり", "imi", "x"]], items, "merge")
    words = [c for c in plan.changes if c.entity_type is EntityType.vocab]
    assert [(c.op.value, c.entity_id) for c in words] == [("update", "w1")]
    assert words[0].data["kanji"] is None and words[0].data["anchor"] == "味"


def test_kana_spelling_under_kanji_key_stays_as_written():
    items = [_kanji("k1", "味")]
    plan = _plan([["kanji", "味", "tango", "あじ", "imi", "x"]], items, "merge")
    created = [c for c in plan.changes if c.entity_type is EntityType.vocab]
    assert [(c.op.value, c.data["kanji"], c.data["anchor"]) for c in created] == [("create", "味", None)]

    # Re-importing the same row matches the stored word instead of adding another.
    items = [_kanji("k1", "味"), _word("w1", "味", None, "あじ")]
    plan = _plan([["kanji", "味", "tango", "あじ", "imi", "x"]], items, "mirror")
    assert [c for c in plan.changes if c.entity_type is EntityType.vocab] == []


def test_sheet_kanji_key_undoes_an_anchor_fix_without_a_duplicate():
    items = [_kanji("k1", "味"), _word("w1", None, "味", "あっさり")]
    plan = _plan([["kanji", "味", "tango", "あっさり", "imi", "x"]], items, "merge")
    words = [c for c in plan.changes if c.entity_type is EntityType.vocab]
    assert [(c.op.value, c.entity_id) for c in words] == [("update", "w1")]
    assert words[0].data["kanji"] == "味" and words[0].data["anchor"] is None


def test_mirror_removes_kana_words_only_when_mirroring():
    items = [_kanji("k1", "味"), _word("w1", None, None, "あっさり"), _word("w2", "味", None, "味<あじ>")]
    sheet = [["kanji", "味", "imi", "x"], ["kanji", "味", "tango", "味<あじ>", "imi", "x"]]
    deleted = lambda plan: [c.entity_id for c in plan.changes if c.op.value == "delete"]  # noqa: E731
    assert deleted(_plan(sheet, items, "merge")) == []
    assert deleted(_plan(sheet, items, "mirror")) == ["w1"]


def test_bad_rows_become_issues():
    parsed = parse_sheets(
        {
            "s": [
                ["kanji", "二", "imi"],
                ["kanji", "一二", "imi", "x"],
                ["kanji", "一", "tango", "一<いち>"],
                ["foo", "bar"],
                ["kanji", "一", "imi", "a"],
                ["kanji", "一", "imi", "b"],
            ]
        }
    )
    messages = " | ".join(i.message for i in parsed.issues)
    assert "'imi' has no value" in messages
    assert "single character" in messages
    assert "Word has no meaning" in messages
    assert "not recognised" in messages
    assert "defined twice" in messages
    assert parsed.kanji["一"]["meaning"] == {"cs": "a"}


def test_sets_and_lessons():
    parsed = parse_sheets({"sets": load_fixture("test-data-set.json")})
    first = parsed.collections["1"]
    assert first["name"] == "My Different Kanji Dataset"
    assert [lesson["order"] for lesson in first["lessons"]] == sorted(lesson["order"] for lesson in first["lessons"])
    hidden = next(lesson for lesson in first["lessons"] if lesson["key"] == "3")
    assert hidden["hidden"] is True and hidden["kanji"] == ["一", "日", "月"]
    assert parsed.collections["2"]["lessons"][0]["kanji"][:3] == ["一", "二", "三"]


def test_examples_split_on_last_full_stop():
    assert split_example("今日は寒い。Dnes je zima.") == {"text": "今日は寒い。", "translation": "Dnes je zima."}
    assert split_example("今日は寒い。") == {"text": "今日は寒い。", "translation": ""}


def test_csv_reader_handles_bom_and_semicolons():
    raw = "﻿kanji;一;imi;jedna\nkanji;一;tango;一<いち>;imi;jedna\n".encode("utf-8")
    rows = read_csv(raw)
    parsed = parse_sheets({"csv": rows})
    assert parsed.kanji["一"]["meaning"]["cs"] == "jedna" and len(parsed.vocab) == 1
