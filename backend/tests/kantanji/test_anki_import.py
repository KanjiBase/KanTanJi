"""Bringing decks and progress over from Anki, through the API.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import json
import os
import uuid

import pytest

from tests.kantanji.anki_files import Deck, write

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

PACK = ["Q", "A", "UID"]
ONE_CARD = [("{{Q}}", "{{A}}")]
BOTH_WAYS = [("{{Word}}", "{{Reading}}{{Meaning}}"), ("{{Meaning}}", "{{Word}}")]


@pytest.fixture
async def volcano(kanjibase, monkeypatch) -> str:
    """The one word KanjiBase has: 火山, 火.火山tango to a pack. Returns its id."""
    from app.services import anki_import

    # Each test has a KanjiBase of its own at the same address.
    monkeypatch.setattr(anki_import, "_words", None)
    return await kanjibase.add(kanji="火", tango="火<か>山<ざん>", meaning={"cs": "sopka"}, anki_guid="火.火山tango")


def _pack(**more) -> Deck:
    """Two cards of a KanTanJi pack: 火山 each way."""
    return Deck("KanTanJi::Elementary", PACK, [
        ("火.火山tango", ["火山", "sopka", "火.火山tango"]),
        ("火.火山tango-rev", ["sopka", "火山", "火.火山tango-rev"]),
        ("火kanji", ["火", "oheň", "火kanji"]),
    ], ONE_CARD, {0: [(40, 3), (30, 3), (10, 4)], 1: [(20, 2)], 2: [(5, 1)]}, **more)


def _genki() -> Deck:
    return Deck("Genki", ["Word", "Reading", "Meaning"], [
        (None, ["火山", "かざん", "volcano"]),
        (None, ["食べる", "食[た]べる", "to eat"]),
        (None, ["はい", "はい", "yes"]),
        (None, ["駅はどこですか。", "", "Where is the station?"]),
        (None, ["", "", ""]),
    ], BOTH_WAYS, {1: [(9, 3), (3, 3)]})


async def _send(api, auth, path: str, *files, status: int = 200, **choices) -> dict:
    response = await api.post(
        f"/decks/import/anki{path}", headers=auth, data={"choices": json.dumps(choices)},
        files=[("files", (file.name, file.read_bytes(), "application/octet-stream")) for file in files],
    )
    assert response.status_code == status, response.text
    return response.json()


async def _known(api, auth) -> dict[tuple[str, str], int]:
    """How many reviews the schedule counts, by item and skill."""
    states = (await api.get("/schedule", headers=auth)).json()["states"]
    return {(one["item"], one["skill"]): one["reviews"] for one in states}


async def _own_decks(api, auth) -> dict[str, dict]:
    decks = (await api.get("/decks", headers=auth)).json()["decks"]
    return {deck["title"]: deck for deck in decks if deck["is_owner"]}


async def _words(api, auth, title: str) -> dict[str, dict]:
    deck = (await _own_decks(api, auth))[title]
    entries = (await api.get(f"/decks/{deck['id']}", headers=auth)).json()["entries"]
    return {word["surface"]: word for entry in entries for word in entry["vocab"]}


async def test_the_progress_of_a_pack_moves_over(api, register, volcano, tmp_path):
    auth, file = await register("student"), write(tmp_path / "pack.apkg", [_pack()])
    [deck] = (await _send(api, auth, "/preview", file))["decks"]
    assert (deck["name"], deck["counts"]["recognised"], deck["reviews"], deck["suggested"]) == (
        "KanTanJi::Elementary", 3, 5, "progress",
    )
    assert await _known(api, auth) == {}

    # Its words are KanjiBase's already, so no deck is made of them.
    assert await _send(api, auth, "", file) == {"decks": [], "reviews": 5, "items": 2}
    assert await _own_decks(api, auth) == {}
    assert await _known(api, auth) == {
        (f"word:{volcano}", "meaning"): 3, (f"word:{volcano}", "recall"): 1, ("kanji:火", "meaning"): 1,
    }


async def test_importing_again_adds_only_what_is_new(api, register, volcano, tmp_path):
    auth, pack = await register("student"), _pack()
    first = write(tmp_path / "first.apkg", [pack])
    await _send(api, auth, "", first)
    before = await _known(api, auth)
    assert (await _send(api, auth, "", first))["reviews"] == 0
    assert await _known(api, auth) == before
    # Somebody else's import of the same file is their own.
    assert (await _send(api, await register("student"), "", first))["reviews"] == 5


async def test_reviews_say_what_is_known_and_count_for_nothing_else(api, register, volcano, tmp_path):
    auth = await register("student")

    async def elsewhere() -> list:
        stats = (await api.get("/stats/me", params={"days": 0}, headers=auth)).json()
        garden = (await api.get("/garden", headers=auth)).json()
        return [stats["totals"], garden["bamboo"], garden.get("streak"), (await api.get("/schedule", headers=auth)).json()["last_cards_at"]]

    before = await elsewhere()
    await _send(api, auth, "", write(tmp_path / "pack.apkg", [_pack()]))
    assert await elsewhere() == before
    states = (await api.get("/schedule", headers=auth)).json()["states"]
    firm = next(one for one in states if one["skill"] == "meaning" and one["item"].startswith("word:"))
    assert firm["stability"] > 21 and firm["lapses"] == 0


async def test_another_deck_becomes_ones_own_with_its_progress(api, register, volcano, tmp_path):
    auth, file = await register("student"), write(tmp_path / "genki.colpkg", [_genki()])
    [deck] = [one for one in (await _send(api, auth, "/preview", file))["decks"] if one["name"] == "Genki"]
    counts = {name: count for name, count in deck["counts"].items() if count}
    assert (counts, deck["suggested"]) == ({"recognised": 1, "own": 2, "phrases": 1, "blank": 1}, "deck")

    result = await _send(api, auth, "", file, decks={"Genki": {"action": "deck", "title": "My Genki", "language": "en"}}, language="cs")
    assert (result["decks"], result["reviews"]) == (["My Genki"], 2)
    words = await _words(api, auth, "My Genki")
    assert {surface: (word["reading"], word["kb_entity_id"]) for surface, word in words.items()} == {
        "火山": ("かざん", volcano), "食べる": ("たべる", None), "はい": ("はい", None),
    }
    # KanjiBase's meaning, and the card's in a language it has none in.
    assert words["火山"]["meanings"] == {"cs": "sopka", "en": "volcano"}
    assert await _known(api, auth) == {(f"word:{words['食べる']['id']}", "meaning"): 2}

    # The next export goes on with the words that deck has.
    [again] = [one for one in (await _send(api, auth, "/preview", file))["decks"] if one["name"] == "Genki"]
    assert (again["counts"]["recognised"], again["suggested"]) == (3, "progress")


async def test_fields_no_part_of_the_word_took_are_kept_as_its_notes(api, register, volcano, tmp_path):
    deck = Deck("Mine", ["Word", "Reading", "Meaning", "Example", "Remark", "Picture"], [
        (None, ["学校", "がっこう", "school", "学校[がっこう]に 行[い]く<br>Jdu do školy.", "<b>Often</b> &amp; [sound:a.mp3]", "<img src='a.png'>"]),
    ], [("{{Word}}", "{{Meaning}}")])
    auth, file = await register("student"), write(tmp_path / "mine.apkg", [deck])
    await _send(api, auth, "", file, decks={"Mine": {"action": "deck", "title": "Mine"}}, language="cs")

    notes = (await _words(api, auth, "Mine"))["学校"]["notes"]
    # In the note type's order, furigana in the app's markup, a field with no text left out.
    assert [(note["label"], note["text"]) for note in notes["cs"]] == [
        ("Example", "学校<がっこう>に行<い>く\nJdu do školy."),
        ("Remark", "Often &"),
    ]


async def test_a_copy_of_kanjibases_deck_gives_way_to_it(api, register, course, volcano, tmp_path):
    from sqlalchemy import update

    from app.db import models
    from app.db.session import session_scope

    order = await course({"L1": [("火山", "かざん", "sopka")]})
    async with session_scope() as session:
        await session.execute(
            update(models.VocabItem).where(models.VocabItem.id == uuid.UUID(order["words"]["火山"])).values(kb_entity_id=volcano)
        )
    auth = await register("student")
    [pack] = (await _send(api, auth, "/preview", write(tmp_path / "pack.apkg", [_pack()])))["decks"]
    assert (pack["suggested"], pack["extra"]) == ("kanjibase", 0)
    assert [(unit["deck_id"], unit["lesson"], unit["words"]) for unit in pack["kanjibase"]] == [(order["slug"], "L1", 1)]

    file = write(tmp_path / "genki.apkg", [_genki()])
    [genki] = (await _send(api, auth, "/preview", file))["decks"]
    assert (genki["suggested"], genki["kanjibase"]) == ("deck", [])
    # Asked for all the same: only the words the order lacks become a deck.
    done = await _send(api, auth, "", file, decks={"Genki": {"action": "kanjibase", "title": "Beside it"}})
    assert (done["decks"], done["reviews"]) == (["Beside it"], 2)
    [made] = [deck for deck in (await api.get("/decks", headers=auth)).json()["decks"] if deck["is_owner"]]
    entries = (await api.get(f"/decks/{made['id']}", headers=auth)).json()["entries"]
    assert {word["surface"] for entry in entries for word in entry["vocab"]} == {"食べる", "はい"}


async def test_a_deck_left_out_leaves_nothing(api, register, volcano, tmp_path):
    auth = await register("student")
    file = write(tmp_path / "all.colpkg", [_pack(), _genki()])
    skip = {"action": "skip"}
    result = await _send(api, auth, "", file, decks={"Genki": skip, "KanTanJi::Elementary": skip})
    assert result == {"decks": [], "reviews": 0, "items": 0}
    assert (await _known(api, auth), await _own_decks(api, auth)) == ({}, {})


async def test_a_word_that_could_be_several_is_the_one_the_learner_says(api, register, kanjibase, volcano, tmp_path):
    person = await kanjibase.add(kanji="人", tango="人<ひと>", meaning={"cs": "člověk"})
    notes = [("a", ["人", "じん", "~ people"]), ("b", ["人", "じん", "person"]), ("c", ["人", "じん", "x"])]
    file = write(tmp_path / "a.apkg", [Deck("D", ["Word", "Reading", "Meaning"], notes, BOTH_WAYS, {n: [(3, 3)] for n in range(3)})])
    auth = await register("student")
    preview = await _send(api, auth, "/preview", file)
    assert [(one["note"], [word["kb_entity_id"] for word in one["candidates"]]) for one in preview["unsure"]] == [
        (note, [person]) for note in "abc"
    ]
    # One is that word, one is not; nothing is said about the third.
    await _send(api, auth, "", file, words={"a": person, "b": None}, decks={"D": {"action": "progress"}})
    assert await _known(api, auth) == {(f"word:{person}", "meaning"): 1}


async def test_the_learner_can_say_which_field_is_what(api, register, volcano, tmp_path):
    deck = Deck("D", ["Note", "Word"], [(None, ["犬", "火山"])], [("{{Word}}", "")], {0: [(3, 3)]})
    file, auth = write(tmp_path / "a.apkg", [deck]), await register("student")
    [kind] = (await _send(api, auth, "/preview", file))["note_types"]
    assert (kind["fields"], kind["chosen"]["word"]) == ({"Note": "犬", "Word": "火山"}, "Note")
    chosen = {kind["id"]: {"word": "Word"}}
    assert (await _send(api, auth, "/preview", file, fields=chosen))["decks"][0]["counts"]["recognised"] == 1
    await _send(api, auth, "", file, fields=chosen)
    assert await _known(api, auth) == {(f"word:{volcano}", "meaning"): 1}


async def test_another_file_has_the_text_a_card_lost(api, register, volcano, tmp_path):
    kinds = {"fields": ["Word", "Reading", "Meaning"], "cards": BOTH_WAYS}
    blank = write(tmp_path / "now.colpkg", [Deck("Genki", notes=[("g1", ["", "", ""])], reviews={0: [(3, 3)]}, **kinds)])
    whole = write(tmp_path / "old.apkg", [Deck("Shared", notes=[("g1", ["火山", "かざん", "volcano"])], **kinds)])
    auth = await register("student")
    assert (await _send(api, auth, "", blank))["reviews"] == 0
    assert (await _send(api, auth, "", blank, whole))["reviews"] == 1
    assert await _known(api, auth) == {(f"word:{volcano}", "meaning"): 1}


async def test_linking_an_own_word_keeps_what_anki_knew_of_it(api, register, kanjibase, volcano, tmp_path):
    auth = await register("student")
    file = write(tmp_path / "a.apkg", [_genki()])
    await _send(api, auth, "", file, decks={"Genki": {"action": "deck"}})
    word = (await _words(api, auth, "Genki"))["食べる"]
    entity = await kanjibase.add(kanji="食", tango="食<た>べる", meaning={"cs": "jíst"})
    paired = await api.post(f"/words/{word['id']}/pair", json={"kb_entity_id": entity, "kb_choice": "keep"}, headers=auth)
    assert paired.status_code == 204, paired.text
    assert await _known(api, auth) == {(f"word:{entity}", "meaning"): 2}
    assert (await _send(api, auth, "", file, decks={"Genki": {"action": "progress"}}))["reviews"] == 0


async def test_what_cannot_be_read_is_refused_and_leaves_nothing(api, register, volcano, tmp_path, monkeypatch):
    from app.core.config import get_settings

    auth = await register("student")
    broken = tmp_path / "broken.apkg"
    broken.write_bytes(b"not a package")
    assert "not an Anki export" in (await _send(api, auth, "/preview", broken, status=400))["detail"]
    assert "not an Anki export" in (await _send(api, auth, "", broken, status=400))["detail"]
    file = write(tmp_path / "pack.apkg", [_pack()])
    assert (await api.post("/decks/import/anki", files={"files": file.read_bytes()})).status_code == 401
    unread = await api.post("/decks/import/anki", data={"choices": "["}, files={"files": file.read_bytes()}, headers=auth)
    assert unread.status_code == 422
    monkeypatch.setattr(get_settings(), "anki_max_bytes", 10)
    await _send(api, auth, "/preview", file, status=413)
    assert await _known(api, auth) == {}


async def test_an_empty_kanjibase_knows_no_words(api, register, kanjibase, tmp_path, monkeypatch):
    from app.services import anki_import

    monkeypatch.setattr(anki_import, "_words", None)
    file = write(tmp_path / "a.apkg", [_genki()])
    [deck] = (await _send(api, await register("student"), "/preview", file))["decks"]
    assert (deck["counts"]["recognised"], deck["counts"]["own"]) == (0, 3)


async def test_without_kanjibase_nothing_is_guessed(api, register, unreachable_kanjibase, tmp_path, monkeypatch):
    from app.services import anki_import

    monkeypatch.setattr(anki_import, "_words", None)
    file = write(tmp_path / "pack.apkg", [_pack()])
    await _send(api, await register("student"), "/preview", file, status=503)
