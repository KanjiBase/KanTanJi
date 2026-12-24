"""Meanings are strict per language in the library, and a personal deck keeps its own."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

from app.exercises.base import GeneratorContext, usable_vocab
from app.exercises.registry import available_exercises
from app.models.deck import Deck, KanjiEntry, VocabItem

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[3] / "data" / "meaning-fixtures.json").read_text(encoding="utf-8")
)


def _word(surface: str, reading: str, imi: str, meanings: dict[str, str], *, library: bool = True) -> VocabItem:
    return VocabItem(
        id=str(uuid.uuid4()), deck_id="d", kanji=surface[0], tango_raw=surface, surface=surface,
        reading=reading, segments=[], imi=imi, meanings=meanings, library=library,
    )


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda case: case["name"])
def test_shared_fixtures(case):
    word = _word("一", "いち", case["imi"], case["meanings"], library=case["library"])
    assert word.meaning_in(case["language"]) == case["meaning"]


def _mixed_deck() -> Deck:
    words = [
        _word("一", "いち", "jedna", {"cs": "jedna", "hr": "jedan"}),
        _word("二", "に", "dva", {"cs": "dva", "hr": "dva"}),
        _word("三", "さん", "tři", {"cs": "tři"}),
        _word("四", "よん", "čtyři", {}, library=False),
    ]
    return Deck(
        id="d", db_id=uuid.uuid4(), title="Mixed",
        entries=[KanjiEntry(kanji=word.surface, vocab=[word]) for word in words],
    )


@pytest.mark.parametrize("exercise", [e for e in available_exercises() if "word" in e.item_types], ids=lambda e: e.key)
def test_every_exercise_accepts_only_what_exists_in_the_language(exercise):
    pool = exercise.pool(_mixed_deck(), GeneratorContext(language="hr"))
    assert [item.surface for item in pool] == ["一", "二", "四"]


@pytest.mark.parametrize("exercise", [e for e in available_exercises() if not e.self_graded], ids=lambda e: e.key)
def test_a_custom_deck_asks_only_what_exists_in_the_language(exercise):
    deck = _mixed_deck()
    context = GeneratorContext(question_count=10, choice_count=4, language="hr")
    assert [item.surface for item in usable_vocab(deck, context)] == ["一", "二", "四"]
    questions = exercise.generate(deck, context)
    assert {q.prompt.surface for q in questions} == {"一", "二", "四"}
    assert "tři" not in {option.text for q in questions for option in q.options}
