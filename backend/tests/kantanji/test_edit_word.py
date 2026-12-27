"""Correcting a word of a deck of one's own, from wherever it is shown.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)


async def _words(api, auth, deck_id: str) -> dict[str, dict]:
    response = await api.get(f"/decks/{deck_id}", headers=auth)
    assert response.status_code == 200, response.text
    return {word["surface"]: word for entry in response.json()["entries"] for word in entry["vocab"]}


def _edit(tango: str = "山<やま>", meaning: str = "hora", language: str = "cs") -> dict:
    return {"tango": tango, "meaning": meaning, "language": language}


async def test_the_owner_corrects_the_furigana_and_the_meaning(api, register, own_deck):
    auth = await register("student")
    deck = await own_deck(auth)
    word = (await _words(api, auth, deck))["山"]

    response = await api.patch(f"/words/{word['id']}", json=_edit("山<さん>", "vrch"), headers=auth)
    assert response.status_code == 204, response.text
    changed = (await _words(api, auth, deck))["山"]
    assert (changed["tango_raw"], changed["reading"], changed["imi"], changed["meanings"]) == (
        "山<さん>", "さん", "vrch", {"cs": "vrch"},
    )
    assert changed["segments"] == [{"text": "山", "ruby": "さん"}]


async def test_a_meaning_in_another_language_is_added_beside_it(api, register, own_deck):
    auth = await register("student")
    deck = await own_deck(auth)
    word = (await _words(api, auth, deck))["山"]
    for edit in (_edit(meaning="vrch"), _edit(meaning="mountain", language="en")):
        response = await api.patch(f"/words/{word['id']}", json=edit, headers=auth)
        assert response.status_code == 204, response.text
    changed = (await _words(api, auth, deck))["山"]
    assert (changed["imi"], changed["meanings"]) == ("vrch", {"cs": "vrch", "en": "mountain"})


async def test_nobody_else_and_no_library_word_can_be_corrected_here(api, register, own_deck, course):
    owner, other = await register("student"), await register("student")
    deck = await own_deck(owner)
    word = (await _words(api, owner, deck))["山"]
    library = await course({"1": [("日", "ひ", "den")]})

    for path in (f"/words/{word['id']}", f"/words/{library['words']['日']}"):
        response = await api.patch(path, json=_edit("日<にち>"), headers=other)
        assert response.status_code == 404, response.text
    assert (await _words(api, owner, deck))["山"]["tango_raw"] == "山<やま>"


@pytest.mark.parametrize("edit", [_edit(" "), _edit(meaning=" "), _edit("山")], ids=["no word", "no meaning", "no reading"])
async def test_a_correction_that_is_not_a_whole_word_is_refused(api, register, own_deck, edit):
    auth = await register("student")
    deck = await own_deck(auth)
    word = (await _words(api, auth, deck))["山"]
    response = await api.patch(f"/words/{word['id']}", json=edit, headers=auth)
    assert response.status_code == 400, response.text
    assert (await _words(api, auth, deck))["山"]["tango_raw"] == "山<やま>"
