"""Telling which word an Anki note is about, without a server."""

from __future__ import annotations

import io
import sqlite3
import time
import zipfile
from pathlib import Path

import pytest

from app.services import anki_package
from app.services.anki_match import KanjiBaseWords, Roles, guess_roles, markup, match_note, skill_of
from app.services.anki_package import AnkiPackageError, Deadline, Note, NoteType, read_package, text_of
from tests.kantanji.anki_files import Deck, write

ROLES = Roles("Word", "Reading", "Meaning")
TYPE = NoteType(1, "Any", ["Word", "Reading", "Meaning", "UID"], [{"Word"}])


def _word(entity_id: str, tango: str, kanji: str | None = None, pack_id: str | None = None, **more) -> dict:
    return {"id": entity_id, "tango": tango, "kanji": kanji, "anki_guid": pack_id, "meaning": {"cs": entity_id}, **more}


WORDS = KanjiBaseWords({
    "kanji": [{"id": "k", "char": "星"}],
    "vocab": [
        _word("meteor", "流<りゅう>星<せい>", "星", "星.流星tango"),
        _word("cold", "風邪<かぜ>", "風", "風.風邪tango"),
        _word("person", "人<ひと>", "人", "人.人tango"),
        _word("today-kyou", "＜今日＞＜きょう＞", "今", "今.今日tango"),
        _word("today-konnichi", "今<こん>日<にち>", "日", "日.今日tango"),
        _word("school-under-second", "学<がっ>校<こう>", "校", "校.学校tango"),
        _word("school-under-first", "学<がっ>校<こう>", "学", "学.学校tango"),
        _word("foot", "～足<そく>", "足", "足.～足tango"),
    ],
    "translation": [{"id": "t", "target_type": "vocab", "target_id": "cold", "lang": "en", "meaning": "a cold"}],
})
DICTIONARY = {"背中": {"せなか": "背<せ>中<なか>"}, "上手": {"じょうず": "上手<じょうず>", "うわて": "上<うわ>手<て>"}}


def _match(word: str = "", reading: str = "", meaning: str = "", *, guid: str = "x9!f", uid: str = "", words=WORDS):
    texts = (word, reading, meaning, uid)
    note = Note(1, guid, TYPE, dict(zip(TYPE.fields, map(text_of, texts))))
    return match_note(note, ROLES, words, lambda surface: DICTIONARY.get(surface, {}))


@pytest.mark.parametrize(("guid", "state", "what", "reverse"), [
    ("星.流星tango", "known", "meteor", False),
    ("星.流星tango-rev", "known", "meteor", True),
    ("星kanji", "kanji", "星", False),
    ("星-rev", "kanji", "星", True),  # The first packs named a kanji by itself.
    ("古.流星tango", "known", "meteor", False),  # Moved under another kanji since.
])
def test_a_card_of_kantanjis_packs_is_known_by_its_id_whatever_is_on_it(guid, state, what, reverse):
    for match in (_match("changed", "by", "hand", guid=guid), _match(guid="new!id", uid=guid)):
        assert (match.state, match.known.id if match.known else match.kanji, match.reverse) == (state, what, reverse)


@pytest.mark.parametrize(("word", "reading", "meaning", "tango"), [
    ("風邪", "風邪[かぜ]", "cold", "風邪<かぜ>"),
    ("風邪", "かぜ", "cold", "風邪<かぜ>"),
    ("風邪 (かぜ)", "", "cold", "風邪<かぜ>"),
    ("風邪. かぜ", "", "cold", "風邪<かぜ>"),
    ("風邪", "", "かぜ<br>cold", "風邪<かぜ>"),
    ("風邪", "", "かぜ cold; flu", "風邪<かぜ>"),
    ("<ruby>風邪<rt>かぜ</rt></ruby>", "", "cold", "風邪<かぜ>"),
    ("<div>風邪</div><script>var 星 = 1</script>[sound:a.mp3]", "", "cold", "風邪"),
])
def test_the_ways_decks_write_a_word(word, reading, meaning, tango):
    match = _match(word, reading, meaning)
    assert (match.state, match.known.id, match.own.tango) == ("known", "cold", tango)
    assert "かぜ" not in match.own.meaning
    assert match.known.meanings == {"cs": "cold", "en": "a cold"}


def test_a_word_that_could_be_several_is_asked_about():
    several = _match("今日", "", "today")
    assert (several.state, {word.id for word in several.candidates}) == ("unsure", {"today-kyou", "today-konnichi"})
    assert _match("今日", "きょう").known.id == "today-kyou"
    # Read otherwise than KanjiBase's: another word, or not.
    assert _match("人", "じん", "~ people").state == "unsure"
    # Listed under each of its kanji, it is still one word: that of its first.
    assert _match("学校").known.id == "school-under-first"


def test_what_kanjibase_lacks():
    assert _match("犬", "いぬ", "dog").state == "own"
    assert (_match("猫").state, _match("猫").kanji) == ("kanji", "猫")
    # The dictionary says how it is read, unless there is more than one way.
    assert _match("背中", "", "back").own.tango == "背<せ>中<なか>"
    assert _match("上手", "", "good at").state == "incomplete"
    assert _match("犬小屋", "いぬごや").state == "incomplete"
    assert _match("駅はどこですか？", "", "Where is the station?").state == "phrase"
    assert (_match().state, _match("station").state) == ("blank", "other")


def test_remarks_and_other_spellings_are_not_the_word():
    assert _match("静か(な)", "しずか", "quiet").own.tango == "静<しず>か"
    assert _match("いい (irregular conjugation)", "いい", "good").own.surface == "いい"
    assert _match("温める, 加熱する", "", "あたためる warm").own.tango == "温<あたた>める"


@pytest.mark.parametrize(("surface", "reading", "expected"), [
    ("空き家", "あきや", "空<あ>き家<や>"),
    ("バス停", "ばすてい", "バス停<てい>"),
    ("時々", "ときどき", "<時々><ときどき>"),
    ("学校", "がっこう", "学校<がっこう>"),
    ("ほとんど", "ほとんど", "ほとんど"),
    ("食べる", "のむ", "食べる"),
])
def test_a_reading_goes_over_its_kanji(surface, reading, expected):
    assert markup(surface, reading) == expected


def test_which_field_is_what_is_read_off_the_notes():
    def roles(fields: list[str], *notes: list[str]) -> Roles:
        kind = NoteType(1, "Any", fields, [])
        return guess_roles(kind, [Note(i, "", kind, dict(zip(fields, map(text_of, one)))) for i, one in enumerate(notes)])

    assert roles(["Význam", "Čtení", "Slovo"], ["pes", "いぬ", "犬"], ["jídlo", "たべもの", "食べ物"]) == ("Slovo", "Čtení", "Význam")
    assert roles(["ID", "Front", "Back"], ["12", "犬", "dog"], ["13", "あの", "um"], ["14", "", ""]) == ("Front", None, "Back")
    assert roles(["Front"], [""]) == (None, None, None)


def test_a_card_trains_what_it_asks_for():
    assert [skill_of(front, ROLES) for front in ({"Word"}, {"Reading"}, {"Meaning"}, {"Meaning", "Word"}, set())] == [
        "meaning", "meaning", "recall", "meaning", "meaning",
    ]


@pytest.mark.parametrize("name", ["new.apkg", "new.colpkg", "old.apkg", "old.colpkg"])
def test_every_format_of_an_export_reads_the_same(tmp_path, name):
    deck = Deck(
        "A::B", ["Word", "Meaning"], [("星.流星tango", ["流星", "meteor"]), (None, ["犬", "dog"])],
        [("{{Word}}", "{{Meaning}}"), ("{{furigana:Meaning}}", "{{Word}}")], {0: [(3, 3), (1, 1)]},
    )
    with write(tmp_path / name, [deck], legacy=name.startswith("old")).open("rb") as file:
        cards = read_package(file, max_unpacked=1 << 28)
    assert [(card.deck, card.place, card.front, [review.ease for review in card.reviews]) for card in cards] == [
        ("A::B", 0, {"Word"}, [3, 1]), ("A::B", 1, {"Meaning"}, []), ("A::B", 0, {"Word"}, []), ("A::B", 1, {"Meaning"}, []),
    ]
    assert (cards[0].note.guid, cards[0].note.fields["Word"].flat) == ("星.流星tango", "流星")


def test_a_word_made_to_be_hard_is_soon_done_with():
    started = time.monotonic()
    # Each kanji could take any part of the reading: there are millions of ways, and none fits.
    assert markup("山あ" * 20 + "山い", "あ" * 60) == "山あ" * 20 + "山い"
    assert markup("山" * 100, "あ" * 100) == "山" * 100
    for text in ("[" * 50_000, "あ[" * 50_000, "(" * 50_000, "[sound:" * 20_000, "<rt>" * 20_000, "<!--" * 20_000):
        _match(text, text, text)
    assert time.monotonic() - started < 5


#: Makes what SQLite's own list of a file says about itself a lie.
DISGUISED = "PRAGMA writable_schema = ON; UPDATE sqlite_master SET type = 'table' WHERE type = 'view'"
REVLOG_VIEW = "ALTER TABLE revlog RENAME TO r; CREATE VIEW revlog AS SELECT * FROM r"


@pytest.mark.parametrize("sql", [
    REVLOG_VIEW,
    f"{REVLOG_VIEW}; {DISGUISED}",
    "DROP TABLE revlog; CREATE VIRTUAL TABLE revlog USING fts5(id, cid, ease, type)",
    "DROP TABLE revlog; CREATE TABLE revlog (id, cid, ease, type AS (ease || ease))",
])
def test_a_database_that_would_compute_what_is_read_is_refused(tmp_path, sql):
    with _changed(tmp_path, sql).open("rb") as file, pytest.raises(AnkiPackageError):
        read_package(file, max_unpacked=1 << 28)


def test_what_else_is_in_the_database_is_not_looked_at(tmp_path):
    path = _changed(tmp_path, "CREATE TRIGGER t AFTER INSERT ON cards BEGIN SELECT 1; END; CREATE VIEW v AS SELECT * FROM notes")
    with path.open("rb") as file:
        assert len(read_package(file, max_unpacked=1 << 28)) == 1


def _changed(folder: Path, sql: str) -> Path:
    """An export whose database was tampered with."""
    write(folder / "a.apkg", [Deck("A", ["Word"], [(None, ["犬"])], [("{{Word}}", "")])], legacy=True)
    with zipfile.ZipFile(folder / "a.apkg") as archive:
        name = next(one for one in ("collection.anki21", "collection.anki2") if one in archive.namelist())
        archive.extract(name, folder)
    database = sqlite3.connect(folder / name)
    database.executescript(sql)
    database.close()
    with zipfile.ZipFile(folder / "b.apkg", "w") as archive:
        archive.write(folder / name, name)
    return folder / "b.apkg"


def test_a_collection_with_too_much_in_it_is_refused(tmp_path, monkeypatch):
    path = write(tmp_path / "a.apkg", [Deck("A", ["Word", "More"], [(None, ["犬", ""]), (None, ["猫", ""])], [("{{Word}}", "")])])
    for limit in ("_MOST_NOTES", "_MOST_CARDS", "_MOST_FIELDS", "_MOST_NAMES"):
        with monkeypatch.context() as changed, path.open("rb") as file, pytest.raises(AnkiPackageError, match="too large"):
            changed.setattr(anki_package, limit, 1)
            read_package(file, max_unpacked=1 << 28)


def test_the_text_of_a_collection_counts_in_its_time(tmp_path, monkeypatch):
    """Not only the queries: they are over long before the text is taken apart."""
    path = write(tmp_path / "a.apkg", [Deck("A", ["Word"], [(None, ["犬"])] * 20, [("{{Word}}", "")])])
    read, text_of = [], anki_package.text_of

    def slow(raw: str):
        read.append(raw)
        time.sleep(0.1)
        return text_of(raw)

    monkeypatch.setattr(anki_package, "text_of", slow)
    with path.open("rb") as file, pytest.raises(AnkiPackageError, match="too long"):
        read_package(file, max_unpacked=1 << 28, deadline=Deadline(0.5))
    assert 0 < len(read) < 20


def test_a_file_that_is_no_export_is_refused(tmp_path):
    def zipped(**files: bytes) -> io.BytesIO:
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            for name, content in files.items():
                archive.writestr(name.replace("_", "."), content)
        return data

    for file in (io.BytesIO(b"no zip"), zipped(readme_txt=b"x"), zipped(collection_anki2=b"x" * 5000), zipped(collection_anki21b=b"x")):
        with pytest.raises(AnkiPackageError):
            read_package(file, max_unpacked=1 << 28)
    deck = Deck("A", ["Word"], [(None, ["犬"])], [("{{Word}}", "")])
    with write(tmp_path / "a.apkg", [deck]).open("rb") as file, pytest.raises(AnkiPackageError, match="too large"):
        read_package(file, max_unpacked=1000)
