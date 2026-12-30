"""A reading given for a run of kanji at once, split over them when a deck is
imported, and marked where that was a guess."""

from __future__ import annotations

import os

import pytest

from app.services.furigana_split import reference, split_runs

_needs_db = pytest.mark.skipif(not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set")


@pytest.mark.parametrize(
    ("tango", "split", "guessed"),
    [
        ("自分<じぶん>", "自<じ>分<ぶん>", False),  # the dictionary knows the word
        ("<学校><がっこう>", "学<がっ>校<こう>", False),
        ("お伽噺<とぎばなし>", "お伽<とぎ>噺<ばなし>", True),  # only the kanji's own readings
        ("<一日><ついたち>", "<一日><ついたち>", False),  # read as a whole: left so
        ("食<た>べる", "食<た>べる", False),
    ],
)
def test_a_run_read_whole_is_split_over_its_kanji(tango, split, guessed):
    assert (split_runs(tango, reference()).tango, split_runs(tango, reference()).guessed) == (split, guessed)


async def _words(api, auth, deck_id: str) -> dict[str, dict]:
    response = await api.get(f"/decks/{deck_id}", headers=auth)
    assert response.status_code == 200, response.text
    return {word["surface"]: word for entry in response.json()["entries"] for word in entry["vocab"]}


@_needs_db
async def test_an_imported_deck_marks_the_guesses_until_the_learner_confirms_them(api, register):
    auth = await register("student")
    entries = [
        {"kanji": "自", "vocab": [{"tango": "自分<じぶん>", "imi": "já sám"}]},
        {"kanji": "伽", "vocab": [{"tango": "お伽噺<とぎばなし>", "imi": "pohádka"}]},
    ]
    response = await api.post("/decks/import", json={"slug": "mine", "title": "Mine", "entries": entries}, headers=auth)
    assert response.status_code == 201, response.text
    deck = response.json()["deck"]["id"]

    words = await _words(api, auth, deck)
    assert {surface: (word["tango_raw"], word["furigana_auto"]) for surface, word in words.items()} == {
        "自分": ("自<じ>分<ぶん>", False),
        "お伽噺": ("お伽<とぎ>噺<ばなし>", True),
    }

    tale = words["お伽噺"]
    confirmed = await api.patch(
        f"/words/{tale['id']}", json={"tango": tale["tango_raw"], "meaning": "pohádka", "language": "cs"}, headers=auth
    )
    assert confirmed.status_code == 204, confirmed.text
    assert (await _words(api, auth, deck))["お伽噺"]["furigana_auto"] is False
