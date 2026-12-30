"""Giving an own deck up for KanjiBase's of the same words.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

# Rare characters: no other course of the test database has them.
ORDER = {
    "first": [(chr(0x9E00 + n), f"よみ{chr(0x3041 + n)}", f"první {n}") for n in range(10)],
    "second": [(chr(0x9E40 + n), f"かき{chr(0x3041 + n)}", f"druhé {n}") for n in range(10)],
}


@pytest.fixture
async def order(course) -> dict:
    return await course(ORDER)


@pytest.fixture
def copy_of(api):
    """Imports a deck with these words: (surface, reading, meaning)."""

    async def make(auth: dict, title: str, words: list[tuple[str, str, str]]) -> str:
        entries = [
            {"kanji": surface, "vocab": [{"tango": f"{surface}<{reading}>", "imi": meaning}]} for surface, reading, meaning in words
        ]
        response = await api.post("/decks/import", json={"slug": "own", "title": title, "entries": entries}, headers=auth)
        assert response.status_code == 201, response.text
        return response.json()["deck"]["id"]

    return make


async def _words(api, auth, deck_id: str) -> dict[str, dict]:
    response = await api.get(f"/decks/{deck_id}", headers=auth)
    assert response.status_code == 200, response.text
    return {word["surface"]: word for entry in response.json()["entries"] for word in entry["vocab"]}


async def _compare(api, auth, deck_id: str) -> dict:
    response = await api.get(f"/decks/{deck_id}/kanjibase", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


async def _replace(api, auth, deck_id: str, status: int = 200, **decision) -> dict:
    response = await api.post(f"/decks/{deck_id}/kanjibase", json=decision, headers=auth)
    assert response.status_code == status, response.text
    return response.json()


async def _practise(api, auth, deck_id: str, *word_ids: str) -> None:
    now = datetime.now(UTC).isoformat()
    result = await api.post("/sync", headers=auth, json={"operations": [
        {
            "op_id": str(uuid.uuid4()), "kind": "practice.finished", "created_at": now, "started_at": now, "completed_at": now,
            "meaning_language": "cs", "decks": [{"deck_id": deck_id}],
            "answers": [{"mode": "card_meaning", "deck_id": deck_id, "vocab_id": one, "kanji": "", "rating": "good"} for one in word_ids],
        },
        *({"op_id": str(uuid.uuid4()), "kind": "favourite.set", "item": f"word:{one}", "starred": True, "changed_at": now} for one in word_ids),
    ]})
    assert {one["status"] for one in result.json()["results"]} == {"applied"}, result.text


async def _known(api, auth) -> set[str]:
    return {state["item"] for state in (await api.get("/schedule", headers=auth)).json()["states"]}


async def _starred(api, auth) -> set[str]:
    return {one["item"] for one in (await api.get("/favourites", headers=auth)).json()["favourites"] if one["starred"]}


async def _own(api, auth) -> list[str]:
    return sorted(deck["title"] for deck in (await api.get("/decks", headers=auth)).json()["decks"] if deck["is_owner"])


async def test_a_copy_is_recognised_with_what_differs_and_what_is_only_there(api, register, order, copy_of):
    auth = await register("student")
    [changed, *rest] = ORDER["first"]
    deck = await copy_of(auth, "Copy", [(changed[0], changed[1], "můj překlad"), *rest, ("犬", "いぬ", "pes")])
    found = await _compare(api, auth, deck)
    assert (found["order"], found["total"], found["matched"], found["fits"]) == (order["slug"], 11, 10, True)
    assert [(unit["lesson"], unit["words"], unit["of"], unit["suggested"]) for unit in found["units"]] == [("first", 10, 10, True)]
    assert [(word["surface"], word["meanings"]) for word in found["extras"]] == [("犬", {"": "pes"})]
    [difference] = found["differences"]
    assert (difference["mine"]["meanings"], difference["theirs"]["meanings"]) == ({"": "můj překlad"}, {"cs": changed[2]})


async def test_a_deck_of_ones_own_is_no_copy(api, register, order, copy_of):
    auth = await register("student")
    mixed = await copy_of(auth, "Mixed", [*ORDER["first"][:2], ("犬", "いぬ", "pes")])
    assert (await _compare(api, auth, mixed))["fits"] is False
    alone = await copy_of(auth, "Alone", [("犬", "いぬ", "pes")])
    assert ((await _compare(api, auth, alone))["order"], (await _compare(api, auth, alone))["matched"]) == (None, 0)
    await _replace(api, auth, alone, 400, drop=[(await _words(api, auth, alone))["犬"]["id"]])


async def test_kanjibases_deck_takes_over_what_is_known_and_the_rest_goes_where_it_is_told(api, register, order, copy_of, kanjibase):
    entity = await kanjibase.add(kanji="猫", tango="猫<ねこ>", meaning={"cs": "kočka"})
    auth = await register("student")
    deck = await copy_of(auth, "Copy", [*ORDER["first"], ("犬", "いぬ", "pes"), ("鳥", "とり", "pták"), ("猫", "ねこ", "kocour"), ("魚", "さかな", "ryba")])
    other = await copy_of(auth, "Animals", [("鳥", "とり", "ptáček")])
    words, there = await _words(api, auth, deck), (await _words(api, auth, other))["鳥"]["id"]
    known = [ORDER["first"][0][0], "犬", "鳥", "猫", "魚"]
    await _practise(api, auth, deck, *(words[one]["id"] for one in known))
    built = await api.post("/decks/custom", headers=auth, json={
        "title": "Built", "sources": [{"deck_id": deck, "vocab_ids": [words[ORDER["first"][0][0]]["id"], words["犬"]["id"]]}],
    })
    assert built.status_code == 201, built.text

    result = await _replace(
        api, auth, deck,
        move=[{"word_ids": [words["犬"]["id"]], "new_title": "Dogs"}, {"word_ids": [words["鳥"]["id"]], "to_deck": other}],
        link=[{"word_id": words["猫"]["id"], "kb_entity_id": entity}], drop=[words["魚"]["id"]],
    )
    assert await _own(api, auth) == ["Animals", "Built", "Dogs"]
    assert set(await _words(api, auth, result["deck_ids"][0])) == {"犬"} and result["deck_ids"][1] == other
    theirs = (await _words(api, auth, order["slug"]))[ORDER["first"][0][0]]["kb_entity_id"]
    names = {f"word:{theirs}", f"word:{words['犬']['id']}", f"word:{there}", f"word:{entity}"}
    # What was dropped is known still, should the word ever come back.
    assert await _known(api, auth) == names | {f"word:{words['魚']['id']}"}
    assert names <= await _starred(api, auth)
    assert set(await _words(api, auth, built.json()["deck"]["id"])) == {ORDER["first"][0][0], "犬"}


async def test_nothing_is_dropped_that_was_not_decided_about(api, register, order, copy_of):
    auth = await register("student")
    deck = await copy_of(auth, "Copy", [*ORDER["second"], ("犬", "いぬ", "pes"), ("鳥", "とり", "pták")])
    words = await _words(api, auth, deck)
    refused = await _replace(api, auth, deck, 400, drop=[words["犬"]["id"]])
    assert "changed since" in refused["detail"]
    await _replace(api, auth, deck, 400, drop=[words["犬"]["id"], words["鳥"]["id"], words[ORDER["second"][0][0]]["id"]])
    assert await _own(api, auth) == ["Copy"]
    assert len(await _words(api, auth, deck)) == 12


async def test_without_kanjibase_nothing_is_linked_and_its_address_is_not_told(api, register, order, copy_of, unreachable_kanjibase):
    auth = await register("student")
    deck = await copy_of(auth, "Copy", [*ORDER["first"], ("犬", "いぬ", "pes")])
    word = (await _words(api, auth, deck))["犬"]["id"]
    refused = await _replace(api, auth, deck, 503, link=[{"word_id": word, "kb_entity_id": str(uuid.uuid4())}])
    assert refused["detail"] == "KanjiBase cannot be reached right now."
    assert await _own(api, auth) == ["Copy"]


async def test_only_ones_own_deck(api, register, order, copy_of):
    owner, other = await register("student"), await register("student")
    deck = await copy_of(owner, "Copy", ORDER["first"])
    for path in (deck, str(order["id"])):
        assert (await api.get(f"/decks/{path}/kanjibase", headers=other)).status_code == 404
        await _replace(api, other, path, 400)
    assert await _own(api, owner) == ["Copy"]
