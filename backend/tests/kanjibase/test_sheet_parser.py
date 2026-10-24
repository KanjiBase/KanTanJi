from conftest import load_fixture

from kanjibase.domain.documents import validate_document
from kanjibase.importers.sheet_rows import parse_sheets, split_example
from kanjibase.importers.sources import read_csv


def test_real_sheet_fixture_parses_cleanly():
    parsed = parse_sheets({"real": load_fixture("real-set-test-data.json")})
    assert "一" in parsed.kanji and parsed.kanji["一"]["meaning"] == {"cs": "jedna, první"}
    assert parsed.kanji["一"]["kunyomi"] == ["ひと・つ"]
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
    assert big["onyomi"] == ["ダイ", "タイ"] and big["kunyomi"] == ["おお・きい"]
    assert big["notes"] == [{"label": "note", "text": "**x**", "format": "markdown"}]
    word = parsed.vocab[0]
    assert word["significance"] == 2 and word["labels"] == ["meishi"]
    assert word["anki_guid"] == "大.大学tango"
    assert parsed.kanji["犬"]["significance"] == 1
    assert any("bogus" in i.message for i in parsed.issues)


def test_bad_rows_become_issues():
    parsed = parse_sheets(
        {
            "s": [
                ["kanji", "一", "imi"],
                ["kanji", "一二", "imi", "x"],
                ["kanji", "一", "tango", "一<いち>"],
                ["foo", "bar"],
                ["kanji", "一", "imi", "a"],
                ["kanji", "一", "imi", "b"],
            ]
        }
    )
    messages = " | ".join(i.message for i in parsed.issues)
    assert "Odd number" in messages
    assert "single character" in messages
    assert "need both" in messages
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
