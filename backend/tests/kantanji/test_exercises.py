"""The exercises, against the cases the device's twins are checked with."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

from app.models.deck import Deck, KanjiEntry, Lesson, RubySegment, VocabItem
from app.services.sync_service import _eligible, _grade

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[3] / "data" / "exercise-fixtures.json").read_text(encoding="utf-8")
)


def _word(kanji: str, raw: dict) -> VocabItem:
    meanings = {code: raw[code] for code in ("cs", "en") if code in raw}
    return VocabItem(
        id=raw["id"], deck_id="d", kanji=kanji, tango_raw=raw["surface"], surface=raw["surface"],
        reading=raw["reading"], segments=[RubySegment(text=raw["surface"], ruby=raw["reading"])],
        imi=raw.get("imi", meanings.get("cs", "")), meanings=meanings, library=raw.get("library", True),
        labels=raw.get("labels", []), level=raw.get("level", 0), lesson=raw.get("lesson"),
        kb_entity_id=raw.get("kb"),
    )


def fixture_deck() -> Deck:
    raw = FIXTURES["deck"]
    return Deck(
        id="d", db_id=uuid.uuid4(), title=raw["title"], languages=raw["languages"],
        lessons=[Lesson(key=key, name=key) for key in raw["lessons"]],
        entries=[
            KanjiEntry(
                kanji=entry["kanji"], kana=not entry["kanji"], lesson=entry.get("lesson"),
                vocab=[_word(entry["kanji"], word) for word in entry["words"]],
            )
            for entry in raw["entries"]
        ],
    )


def _pool(deck: Deck, case: dict) -> dict[str, VocabItem]:
    return _eligible(
        deck, case["mode"], case.get("lesson_keys"), case.get("max_level"), case["language"], case.get("labels")
    )


@pytest.mark.parametrize("case", FIXTURES["pools"], ids=lambda c: f"{c['mode']}-{len(c['words'])}")
def test_an_exercise_asks_the_words_it_should(case):
    assert list(_pool(fixture_deck(), case)) == case["words"]


@pytest.mark.parametrize(
    "case", FIXTURES["answers"], ids=lambda c: f"{c['mode']}-{c['word']}-{c.get('text', c.get('chosen'))}"
)
def test_an_answer_is_graded(case):
    deck = fixture_deck()
    pool = _pool(deck, case)
    chosen = case.get("chosen")
    credit, compared = _grade(
        pool[case["word"]], case["mode"], chosen, case.get("text"), case["language"],
        chosen_word=chosen, pool=list(pool.values()), vocab=deck.vocab,
        require_kanji=case.get("require_kanji", False),
    )
    assert credit == case["credit"]
    if "compared" in case:
        assert compared == case["compared"]
