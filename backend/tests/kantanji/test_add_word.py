"""Adding a word to a deck of one's own, as a device hands it in.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid

import httpx
import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)


def _word(deck_id: str, tango: str = "学校<がっこう>", meaning: str = "škola", **fields) -> dict:
    return {
        "op_id": str(uuid.uuid4()), "kind": "word.add",
        "deck_id": deck_id, "tango": tango, "meaning": meaning, "language": "cs", **fields,
    }


async def _sync(api, auth, *operations: dict) -> list[dict]:
    response = await api.post("/sync", json={"operations": list(operations)}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["results"]


async def _add(api, auth, *operations: dict) -> None:
    results = await _sync(api, auth, *operations)
    assert [one["status"] for one in results] == ["applied"] * len(operations), results


async def _entries(api, auth, deck_id: str) -> list[dict]:
    response = await api.get(f"/decks/{deck_id}", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["entries"]


async def _words(api, auth, deck_id: str) -> dict[str, dict]:
    return {word["surface"]: word for entry in await _entries(api, auth, deck_id) for word in entry["vocab"]}


async def test_a_word_joins_a_deck_and_leaves_the_others_as_they_were(api, register, own_deck):
    auth = await register("student")
    deck = await own_deck(auth)
    before = await _words(api, auth, deck)
    await _add(api, auth, _word(deck))
    after = await _words(api, auth, deck)
    word = after.pop("学校")
    assert after == before
    assert (word["reading"], word["imi"], word["meanings"]) == ("がっこう", "škola", {"cs": "škola"})


async def test_words_queued_for_a_new_deck_make_it_once(api, register):
    auth, deck = await register("student"), str(uuid.uuid4())
    await _add(
        api, auth,
        _word(deck, new_deck_title="My words"), _word(deck, "犬<いぬ>", "pes", new_deck_title="My words"),
    )
    listed = (await api.get("/decks", headers=auth)).json()["decks"]
    assert [(one["title"], one["vocab_count"]) for one in listed if one["id"] == deck] == [("My words", 2)]


async def test_sending_it_again_adds_it_once(api, register, own_deck):
    auth = await register("student")
    deck = await own_deck(auth)
    word = _word(deck)
    await _add(api, auth, word)
    [again] = await _sync(api, auth, word)
    assert again["replayed"]
    # Nor when it is typed in a second time.
    await _add(api, auth, _word(deck, meaning="budova"))
    assert (await _words(api, auth, deck))["学校"]["imi"] == "škola"
    assert sum(len(entry["vocab"]) for entry in await _entries(api, auth, deck)) == 5


async def test_a_word_goes_under_a_kanji_the_deck_has(api, register, own_deck):
    auth = await register("student")
    deck = await own_deck(auth)
    await _add(
        api, auth,
        _word(deck, "火山<かざん>", "sopka"), _word(deck, "学校<がっこう>"), _word(deck, "あっさり", "lehce"),
    )
    where = {word["surface"]: entry["kanji"] for entry in await _entries(api, auth, deck) for word in entry["vocab"]}
    assert (where["火山"], where["学校"], where["あっさり"]) == ("山", "学", "")


async def test_only_an_own_imported_deck_takes_words(api, register, own_deck, course, classroom):
    teacher, student = classroom["teacher"], classroom["student"]
    shared = await own_deck(teacher)
    put = await api.put(f"/classrooms/{classroom['id']}/decks/{shared}", headers=teacher)
    assert put.status_code == 204, put.text
    mine = await own_deck(student)
    built = await api.post(
        "/decks/custom", json={"title": "Built", "sources": [{"deck_id": mine, "kanji": ["山"]}]}, headers=student
    )
    assert built.status_code == 201, built.text
    library = await course({"1": [("日", "ひ", "den")]})
    # Naming a new deck does not get around it either.
    for target in (shared, built.json()["deck"]["id"], str(library["id"])):
        for fields in ({}, {"new_deck_title": "Mine"}):
            [result] = await _sync(api, student, _word(target, **fields))
            assert result["status"] == "rejected", (target, result)
    assert "学校" not in await _words(api, teacher, shared)


@pytest.mark.parametrize(
    "fields",
    [{"tango": " "}, {"meaning": " "}, {"tango": "学校"}, {"tango": "あ" * 65}, {"language": "Czech!"}],
    ids=["no word", "no meaning", "no reading", "too long", "no language"],
)
async def test_a_word_that_is_not_whole_is_refused(api, register, own_deck, fields):
    auth = await register("student")
    deck = await own_deck(auth)
    [result] = await _sync(api, auth, _word(deck, **fields))
    assert result["status"] == "rejected"
    assert len(await _words(api, auth, deck)) == 4


async def test_kanjibase_text_or_the_learners_own(api, register, own_deck, kanjibase):
    entity = await kanjibase.add(
        kanji="学", tango="学<がっ>校<こう>", meaning={"cs": "škola", "en": "school"}, labels=["meishi"], tags=["jlpt:N5"]
    )
    auth = await register("student")
    for choice in ("replace", "keep"):
        deck = await own_deck(auth)
        await _add(api, auth, _word(deck, meaning="moje", language="hr", kb_entity_id=entity, kb_choice=choice))
        word = (await _words(api, auth, deck))["学校"]
        assert word["kb_entity_id"] == entity
        if choice == "replace":
            assert word["tango_raw"] == "学<がっ>校<こう>"
            # KanjiBase has no Croatian: the learner's meaning stays for it.
            assert word["meanings"] == {"cs": "škola", "en": "school", "hr": "moje"}
            assert word["imi"] == "škola"
            assert word["labels"] == ["meishi", "jlpt:N5"]
        else:
            assert (word["tango_raw"], word["meanings"], word["labels"]) == ("学校<がっこう>", {"hr": "moje"}, [])


async def test_a_word_is_added_while_kanjibase_is_down(api, register, own_deck, unreachable_kanjibase):
    auth = await register("student")
    deck = await own_deck(auth)
    await _add(api, auth, _word(deck, kb_entity_id=str(uuid.uuid4())))
    word = (await _words(api, auth, deck))["学校"]
    assert (word["imi"], word["kb_entity_id"]) == ("škola", None)
    assert (await api.get("/words/lookup", params={"q": "学校"}, headers=auth)).status_code == 503


async def test_looking_a_word_up(api, register, kanjibase):
    school = await kanjibase.add(kanji="学", tango="学<がっ>校<こう>", meaning={"cs": "škola"})
    await kanjibase.add(kanji="校", tango="学<がっ>校<こう>", meaning={"cs": "škola"})
    await kanjibase.add(kanji="小", tango="小<しょう>学<がっ>校<こう>", meaning={"cs": "základní škola"})
    auth = await register("student")

    async def look_up(query: str) -> dict:
        response = await api.get("/words/lookup", params={"q": query}, headers=auth)
        assert response.status_code == 200, response.text
        return response.json()

    found = await look_up("学校")
    # Listed under two kanji, but one word; the longer one is only similar.
    assert [(word["surface"], word["exact"]) for word in found["words"]] == [("学校", True), ("小学校", False)]
    assert found["words"][0]["kb_entity_id"] == school
    assert {"reading": "がっこう", "tango": "学<がっ>校<こう>"} in found["readings"]
    assert [word["exact"] for word in (await look_up("ガッコウ"))["words"]][0] is True
    assert [word["surface"] for word in (await look_up("základní"))["words"]] == ["小学校"]
    assert (await api.get("/words/lookup", params={"q": "学校"})).status_code == 401


async def test_a_word_added_while_the_deck_is_open_in_the_editor_stays(api, register, own_deck):
    auth = await register("student")
    deck = await own_deck(auth)
    opened = (await api.get(f"/decks/{deck}/editor", headers=auth)).json()
    ids = [word["id"] for entry in opened["document"] for word in entry["vocab"]]
    await _add(api, auth, _word(deck), _word(deck, "火山<かざん>", "sopka"))
    # The editor takes 川 out, and never heard of the new words.
    entries = [entry for entry in opened["document"] if entry["kanji"] != "川"]
    saved = await api.put(
        f"/decks/{deck}/content",
        json={"entries": entries, "lessons": opened["lessons"], "opened_words": ids}, headers=auth,
    )
    assert saved.status_code == 200, saved.text
    assert set(await _words(api, auth, deck)) == {"山", "それ", "これ", "学校", "火山"}


async def test_the_deck_used_last_is_remembered(api, register):
    auth, deck = await register("student"), str(uuid.uuid4())
    value = {"deck_id": deck, "kb_choice": "keep"}
    choice = {
        "op_id": str(uuid.uuid4()), "kind": "preference.set", "key": "words", "value": value,
        "changed_at": "2026-12-01T10:00:00Z",
    }
    await _add(api, auth, choice)
    stored = (await api.get("/preferences", headers=auth)).json()["preferences"]
    assert [(one["key"], one["value"]) for one in stored] == [("words", value)]


async def test_own_decks_listed_under_a_class_are_the_students_alone(api, classroom, own_deck):
    student, teacher = classroom["student"], classroom["teacher"]
    deck = await own_deck(student)
    key, value = f"classDecks:{classroom['id']}", {"deck_ids": [deck]}
    await _add(api, student, {
        "op_id": str(uuid.uuid4()), "kind": "preference.set", "key": key, "value": value,
        "changed_at": "2026-12-01T10:00:00Z",
    })
    stored = (await api.get("/preferences", headers=student)).json()["preferences"]
    assert [(one["key"], one["value"]) for one in stored] == [(key, value)]
    seen = await api.get(f"/classrooms/{classroom['id']}", headers=teacher)
    assert seen.status_code == 200 and deck not in seen.text
    assert (await api.get(f"/decks/{deck}", headers=teacher)).status_code == 404
