from __future__ import annotations

from conftest import kanji_doc, seed, vocab_doc

from kanjibase.domain.documents import EntityType
from kanjibase.domain.search import SearchIndex, fold, fold_reading, romaji_to_kana


def _index() -> SearchIndex:
    kanji = {
        "一": {"char": "一", "meaning": {"cs": "jedna, první", "en": "one"}, "onyomi": ["イチ", "イツ"], "kunyomi": ["ひと・つ", "ひと～"]},
        "学": {"char": "学", "meaning": {"cs": "učení", "en": "study, learning"}, "onyomi": ["ガク"], "kunyomi": ["まな・ぶ"]},
        "校": {"char": "校", "meaning": {"cs": "škola", "en": "school"}, "onyomi": ["コウ"], "kunyomi": []},
        "生": {
            "char": "生",
            "meaning": {"en": "life"},
            "onyomi": ["セイ", {"text": "ショウ", "significance": 1}],
            "kunyomi": ["い・きる"],
        },
    }
    vocab = {
        "w1": {"kanji": "一", "tango": "一<いち>年<ねん>生<せい>", "meaning": {"cs": "prvňák", "en": "first-year student"}},
        "w2": {"kanji": "学", "tango": "学<がっ>校<こう>", "meaning": {"cs": "škola", "en": "school"}},
        "w3": {"kanji": None, "tango": "あっさり", "meaning": {"en": "lightly"}},
        "w4": {"kanji": "一", "tango": "<一日><ついたち>", "meaning": {"en": "first day of the month"}},
    }
    rows = [(f"k{c}", "kanji", c, d) for c, d in kanji.items()]
    rows += [(i, "vocab", i, d) for i, d in vocab.items()]
    return SearchIndex(rows)


def kanji(query: str, **kw) -> list[str]:
    return [i[1:] for i in _index().search(EntityType.kanji, query, **kw)]


def words(query: str) -> list[str]:
    return _index().search(EntityType.vocab, query)


def test_fold():
    assert fold("První ONE") == "prvni one"
    assert fold("ガク") == "がく"
    assert fold("ｶﾞｸ") == "がく"  # half-width kana keep their voicing mark
    assert fold_reading("ひと・つ") == "ひとつ"


def test_romaji():
    assert romaji_to_kana("gakkou") == "がっこう"
    assert romaji_to_kana("ichi") == "いち"
    assert romaji_to_kana("shimbun") == "しんぶん"
    assert romaji_to_kana("kon'ya") == "こんや"
    assert romaji_to_kana("matcha") == "まっちゃ"
    assert romaji_to_kana("tōkyō") == "とうきょう"
    assert romaji_to_kana("school") is None  # "l" is not romaji


def test_kanji_by_char_and_reading():
    assert kanji("一")[0] == "一"
    assert kanji("いち") == ["一"]  # hiragana finds katakana on'yomi
    assert kanji("イチ") == ["一"]
    assert kanji("ひとつ") == ["一"]  # okurigana dot ignored
    assert kanji("ひと") == ["一"]  # kun stem
    assert kanji("ichi") == ["一"]
    assert kanji("しょう") == ["生"]  # minor reading still found


def test_kanji_by_meaning_without_accents_or_case():
    assert kanji("prvni") == ["一"]
    assert kanji("SCHOOL") == ["校"]
    assert kanji("h") == []  # one letter inside a word is not a match


def test_kanji_through_words():
    assert set(kanji("学校")) == {"学", "校"}  # every kanji of the query
    assert kanji("がっこう") == ["学"]  # exact word reading, listed under 学
    assert kanji("ついたち") == ["一"]  # jukujikun group reading
    assert kanji("いちねんせい") == ["一"]


def test_keys_filter():
    assert kanji("学校", keys=["校"]) == ["校"]


def test_words_by_furigana():
    assert words("いちねん") == ["w1"]  # reading across markup
    assert words("一年") == ["w1"]  # surface without markup
    assert words("ichinensei") == ["w1"]
    assert words("学") == ["w2"]
    assert words("gakkou") == ["w2"]
    assert words("アッサリ") == ["w3"]
    assert words("school") == ["w2"]


def test_all_terms_must_match_and_ranking():
    assert words("first student") == ["w1"]
    # The character itself outranks a kanji found through a word.
    assert kanji("学 がっこう") == ["学"]
    assert kanji("校 がっこう") == []


async def test_entities_endpoint_searches_and_follows_new_revisions(client, reviewer_headers):
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc(tango="一<いち>年<ねん>", meaning="rok")},
        ],
    )

    async def keys(type_: str, q: str) -> list[str]:
        body = (await client.get("/entities", params={"type": type_, "q": q})).json()
        assert body["total"] == len(body["items"])
        return [item["key"] for item in body["items"]]

    assert await keys("kanji", "ichi") == ["一"]
    assert await keys("kanji", "ひとつ") == ["一"]
    assert await keys("vocab", "いちねん") == ["一年"]
    assert await keys("kanji", "二") == []

    # The cached index is rebuilt once a merge moves the head revision.
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "kanji", "data": kanji_doc("二", "dva")}])
    assert await keys("kanji", "dva") == ["二"]
