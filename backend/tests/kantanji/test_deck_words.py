"""Merging one's own decks and moving words between them.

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


@pytest.fixture
def deck_of(api):
    """Imports a deck: ``deck_of(auth, "Title", L1=["山<やま>"], ...)``, a word's
    first character being its kanji, and hiragana ones having none."""

    async def make(auth: dict, title: str, **lessons: list[str]) -> str:
        sections: dict[str, dict] = {}
        for lesson, words in lessons.items():
            for tango in words:
                kanji = "" if "<" not in tango else tango[0]
                section = sections.setdefault(kanji, {"kanji": kanji, "vocab": []})
                word = {"tango": tango, "imi": f"{title} {tango}"}
                (section if kanji else word)["lesson"] = lesson
                section["vocab"].append(word)
        response = await api.post(
            "/decks/import", json={"slug": "own", "title": title, "entries": list(sections.values())}, headers=auth
        )
        assert response.status_code == 201, response.text
        return response.json()["deck"]["id"]

    return make


async def _deck(api, auth, deck_id: str) -> dict:
    response = await api.get(f"/decks/{deck_id}", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


async def _words(api, auth, deck_id: str) -> dict[str, dict]:
    deck = await _deck(api, auth, deck_id)
    found = [word for entry in deck["entries"] for word in entry["vocab"]]
    assert len({word["surface"] for word in found}) == len(found)
    return {word["surface"]: word for word in found}


async def _lessons(api, auth, deck_id: str) -> dict[str, list[str]]:
    deck = await _deck(api, auth, deck_id)
    names = {lesson["key"]: lesson["name"] for lesson in deck["lessons"]}
    out: dict[str, list[str]] = {name: [] for name in names.values()}
    for entry in deck["entries"]:
        for word in entry["vocab"]:
            key = entry.get("lesson") or word.get("lesson")
            out.setdefault(names.get(key, ""), []).append(word["surface"])
    return out


async def _merge(api, auth, *deck_ids: str, title: str = "All", **fields) -> str:
    response = await api.post("/decks/merge", json={"deck_ids": deck_ids, "title": title, **fields}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["deck_id"]


async def _move(api, auth, source: str, *word_ids: str, **fields) -> dict:
    response = await api.post("/decks/words/move", json={"from_deck": source, "word_ids": word_ids, **fields}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


async def _rate(api, auth, deck_id: str, *word_ids: str) -> None:
    now = datetime.now(UTC).isoformat()
    result = await api.post("/sync", headers=auth, json={"operations": [{
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "created_at": now, "started_at": now, "completed_at": now,
        "meaning_language": "cs", "decks": [{"deck_id": deck_id}],
        "answers": [
            {"mode": "card_meaning", "deck_id": deck_id, "vocab_id": one, "kanji": "", "rating": "good"} for one in word_ids
        ],
    }]})
    assert [one["status"] for one in result.json()["results"]] == ["applied"], result.text


async def _known(api, auth) -> dict[str, int]:
    states = (await api.get("/schedule", headers=auth)).json()["states"]
    return {state["item"]: state["reviews"] for state in states}


async def _star(api, auth, item: str) -> None:
    result = await api.post("/sync", headers=auth, json={"operations": [{
        "op_id": str(uuid.uuid4()), "kind": "favourite.set", "item": item, "starred": True, "changed_at": "2026-06-01T10:00:00Z",
    }]})
    assert [one["status"] for one in result.json()["results"]] == ["applied"], result.text


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        ("keep", {"1": ["山", "それ"], "2": ["川"], "3": ["花", "これ"]}),
        ("decks", {"One": ["山", "川", "それ"], "Two": ["花", "これ"]}),
        ("none", {"": ["山", "川", "花", "それ", "これ"]}),
    ],
)
async def test_decks_become_one_with_the_parts_asked_for(api, register, deck_of, parts, expected):
    auth = await register("student")
    one = await deck_of(auth, "One", **{"1": ["山<やま>", "それ"], "2": ["川<かわ>"]})
    two = await deck_of(auth, "Two", **{"3": ["花<はな>", "これ"]})
    before = {**await _words(api, auth, one), **await _words(api, auth, two)}
    merged = await _merge(api, auth, one, two, parts=parts)
    assert merged == one
    assert (await _deck(api, auth, merged))["title"] == "All"
    assert {name: sorted(words) for name, words in (await _lessons(api, auth, merged)).items()} == {
        name: sorted(words) for name, words in expected.items()
    }
    # The same rows, so everything that names them goes on.
    assert {name: word["id"] for name, word in (await _words(api, auth, merged)).items()} == {
        name: word["id"] for name, word in before.items()
    }
    assert [deck["id"] for deck in (await api.get("/decks", headers=auth)).json()["decks"] if deck["is_owner"]] == [one]


async def test_a_word_both_have_is_kept_once_with_what_is_known_about_either(api, register, deck_of):
    auth = await register("student")
    one = await deck_of(auth, "One", L=["山<やま>", "川<かわ>"])
    two = await deck_of(auth, "Two", L=["山<やま>", "山道<やまみち>"])
    first, second = await _words(api, auth, one), await _words(api, auth, two)
    await _rate(api, auth, one, first["山"]["id"])
    await _rate(api, auth, two, second["山"]["id"], second["山道"]["id"])
    await _star(api, auth, f"word:{second['山']['id']}")
    merged = await _merge(api, auth, one, two)
    words = await _words(api, auth, merged)
    assert set(words) == {"山", "川", "山道"}
    assert (words["山"]["id"], words["山"]["imi"]) == (first["山"]["id"], "One 山<やま>")
    assert await _known(api, auth) == {f"word:{words['山']['id']}": 2, f"word:{words['山道']['id']}": 1}
    starred = (await api.get("/favourites", headers=auth)).json()
    assert f"word:{words['山']['id']}" in str(starred) and second["山"]["id"] not in str(starred)


async def test_the_word_linked_to_kanjibase_is_the_one_kept(api, register, deck_of):
    from sqlalchemy import update

    from app.db import models
    from app.db.session import session_scope

    auth = await register("student")
    one, two = await deck_of(auth, "One", L=["山<やま>"]), await deck_of(auth, "Two", L=["山<やま>"])
    mine, linked = (await _words(api, auth, one))["山"]["id"], (await _words(api, auth, two))["山"]["id"]
    entity = str(uuid.uuid4())
    async with session_scope() as session:
        await session.execute(update(models.VocabItem).where(models.VocabItem.id == uuid.UUID(linked)).values(kb_entity_id=entity))
    await _rate(api, auth, one, mine)
    merged = await _merge(api, auth, one, two)
    assert (await _words(api, auth, merged))["山"]["id"] == linked
    assert await _known(api, auth) == {f"word:{entity}": 1}


async def test_decks_built_from_merged_ones_keep_their_words(api, register, deck_of):
    auth = await register("student")
    one = await deck_of(auth, "One", L=["山<やま>", "川<かわ>"])
    two = await deck_of(auth, "Two", L=["山<やま>", "花<はな>", "花火<はなび>", "犬<いぬ>"])
    theirs = await _words(api, auth, two)
    built = await api.post("/decks/custom", headers=auth, json={
        "title": "Built",
        "sources": [{"deck_id": two, "kanji": ["花"], "vocab_ids": [theirs["山"]["id"], theirs["犬"]["id"]]}],
    })
    assert built.status_code == 201, built.text
    await _merge(api, auth, one, two)
    assert set(await _words(api, auth, built.json()["deck"]["id"])) == {"山", "花", "花火", "犬"}


async def test_words_move_to_another_deck_or_a_new_one(api, register, deck_of):
    auth = await register("student")
    one = await deck_of(auth, "One", L=["山<やま>", "山道<やまみち>", "川<かわ>", "それ"])
    two = await deck_of(auth, "Two", M=["川<かわ>"])
    words = await _words(api, auth, one)
    await _rate(api, auth, one, words["川"]["id"], words["山"]["id"])
    [lesson] = (await _deck(api, auth, two))["lessons"]
    done = await _move(api, auth, one, words["山"]["id"], words["川"]["id"], words["それ"]["id"], to_deck=two, lesson=lesson["key"])
    assert (done["moved"], done["joined"]) == (2, 1)
    assert set(await _words(api, auth, one)) == {"山道"}
    there = await _words(api, auth, two)
    assert {name: sorted(names) for name, names in (await _lessons(api, auth, two)).items()} == {"M": sorted(["川", "山", "それ"])}
    assert there["山"]["id"] == words["山"]["id"]
    assert await _known(api, auth) == {f"word:{there['山']['id']}": 1, f"word:{there['川']['id']}": 1}

    made = await _move(api, auth, two, there["山"]["id"], new_title="Mountains", copy_words=True)
    copied = await _words(api, auth, made["deck_id"])
    assert set(copied) == {"山"} and copied["山"]["id"] != there["山"]["id"]
    assert set(await _words(api, auth, two)) == {"川", "山", "それ"}
    again = await _move(api, auth, two, there["山"]["id"], to_deck=made["deck_id"], copy_words=True)
    assert (again["moved"], again["joined"]) == (0, 1)


async def test_only_own_imported_decks_and_their_own_words(api, register, deck_of, course):
    auth, other = await register("student"), await register("student")
    mine, theirs = await deck_of(auth, "Mine", L=["山<やま>"]), await deck_of(other, "Theirs", L=["川<かわ>"])
    library = await course({"L": [("花", "はな", "květ")]})
    word = (await _words(api, auth, mine))["山"]["id"]
    foreign = (await _words(api, other, theirs))["川"]["id"]
    for deck in (theirs, str(library["id"])):
        for path, body in (
            ("merge", {"deck_ids": [mine, deck], "title": "x"}),
            ("words/move", {"from_deck": mine, "word_ids": [word], "to_deck": deck}),
            ("words/move", {"from_deck": deck, "word_ids": [foreign], "to_deck": mine}),
        ):
            assert (await api.post(f"/decks/{path}", json=body, headers=auth)).status_code == 400, (path, body)
    stolen = await api.post("/decks/words/move", json={"from_deck": mine, "word_ids": [foreign], "new_title": "x"}, headers=auth)
    assert stolen.status_code == 400
    assert set(await _words(api, other, theirs)) == {"川"}
    assert [deck["title"] for deck in (await api.get("/decks", headers=auth)).json()["decks"] if deck["is_owner"]] == ["Mine"]
