"""Meanings are strict per language in the library, and a personal deck keeps its own."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

from app.models.deck import Deck, KanjiEntry, VocabItem
from app.services.generators.base import GeneratorContext, usable_vocab
from app.services.generators.registry import available_generators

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


@pytest.mark.parametrize("generator", available_generators(), ids=lambda g: g.key)
def test_a_custom_deck_asks_only_what_exists_in_the_language(generator):
    words = [
        _word("一", "いち", "jedna", {"cs": "jedna", "hr": "jedan"}),
        _word("二", "に", "dva", {"cs": "dva", "hr": "dva"}),
        _word("三", "さん", "tři", {"cs": "tři"}),
        _word("四", "よん", "čtyři", {}, library=False),
    ]
    deck = Deck(
        id="d", db_id=uuid.uuid4(), title="Mixed",
        entries=[KanjiEntry(kanji=word.surface, vocab=[word]) for word in words],
    )
    context = GeneratorContext(question_count=10, choice_count=4, language="hr")
    assert [item.surface for item in usable_vocab(deck, context)] == ["一", "二", "四"]
    questions = generator.generate(deck, context)
    assert {q.prompt.surface for q in questions} == {"一", "二", "四"}
    assert "tři" not in {option.text for q in questions for option in q.options}
