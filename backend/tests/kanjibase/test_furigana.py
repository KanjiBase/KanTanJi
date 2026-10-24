from kanjibase.domain import furigana


def test_per_character_readings():
    parsed = furigana.parse("一<いち>年<ねん>生<せい>")
    assert parsed.ok
    assert parsed.surface == "一年生"
    assert parsed.reading == "いちねんせい"
    assert [s.ruby for s in parsed.segments] == ["いち", "ねん", "せい"]
    assert not parsed.has_group


def test_group_reading_and_okurigana():
    parsed = furigana.parse("<大人><おとな>")
    assert parsed.surface == "大人" and parsed.reading == "おとな" and parsed.has_group
    assert furigana.reading("一<ひと>つ") == "ひとつ"
    assert furigana.strip("一<ひと>つ") == "一つ"


def test_mixed_widths_are_accepted():
    assert furigana.reading("大＜だい＞学<がく>") == "だいがく"
    assert furigana.strip("＜一日＞＜ついたち＞") == "一日"


def test_errors_are_reported_not_rendered():
    assert furigana.parse("一<いち").errors
    assert furigana.parse("<いち>").errors  # reading without base
    assert furigana.parse("一>").errors
    assert furigana.parse("一<>").errors


def test_unannotated_kanji_and_html():
    assert furigana.unannotated_kanji("一年<ねん>") == ["一"]
    html = furigana.to_html("一<いち>", hidden=True)
    assert html == '<ruby>一<rt style="visibility:hidden">いち</rt></ruby>'
    assert furigana.to_html("<b>") .startswith("&lt;") is False  # brackets are markup, not HTML


def test_round_trip_from_segments():
    for text in ["一<いち>年<ねん>", "<大人><おとな>", "大<だい>事<じ>にする"]:
        assert furigana.from_segments(furigana.parse(text).segments) == text


def test_kana_helpers():
    assert furigana.katakana_to_hiragana("イチ") == "いち"
    assert furigana.hiragana_to_katakana("いち") == "イチ"
    assert furigana.is_kanji("日") and not furigana.is_kanji("に")
