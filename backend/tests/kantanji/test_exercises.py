"""The exercises, against the cases the device's twins are checked with."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

from app.exercises.base import GeneratorContext, GradeScope
from app.exercises.registry import DEFAULT_MODE, available_exercises, get_exercise
from app.models.deck import Deck, KanjiEntry, Lesson, RubySegment, VocabItem
from app.models.selection import WordSelection
from app.models.sync import PracticeAnswer
from app.schemas.quiz import QuestionPublic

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
                meanings=entry.get("meanings", {}),
                vocab=[_word(entry["kanji"], word) for word in entry["words"]],
            )
            for entry in raw["entries"]
        ],
    )


def _scope(case: dict) -> GradeScope:
    deck = fixture_deck()
    context = GeneratorContext(
        words=WordSelection(
            lesson_keys=case.get("lesson_keys"), max_level=case.get("max_level"), labels=case.get("labels")
        ),
        language=case["language"], options=case.get("options", {}),
    )
    return GradeScope(deck, get_exercise(case["mode"]).pool(deck, context), context)


def test_the_exercises_are_those_the_device_has():
    assert [
        {
            "key": exercise.key, "skill": exercise.skill, "answer_type": exercise.answer_type,
            "item_types": list(exercise.item_types), "options": list(exercise.options),
            "offline": exercise.offline, "homework": exercise.homework, "self_graded": exercise.self_graded,
        }
        for exercise in available_exercises()
    ] == FIXTURES["exercises"]
    assert DEFAULT_MODE == FIXTURES["exercises"][0]["key"]


@pytest.mark.parametrize("case", FIXTURES["pools"], ids=lambda c: f"{c['mode']}-{len(c['words'])}")
def test_an_exercise_asks_the_words_it_should(case):
    assert [item.id for item in _scope(case).pool] == case["words"]


@pytest.mark.parametrize(
    "case", FIXTURES["answers"], ids=lambda c: f"{c['mode']}-{c['word']}-{c.get('text', c.get('chosen', c.get('rating')))}"
)
def test_an_answer_is_graded(case):
    scope = _scope(case)
    item = next(item for item in scope.pool if item.id == case["word"])
    chosen = case.get("chosen")
    answer = PracticeAnswer(
        vocab_id=item.id, text=case.get("text", chosen), chosen_meaning=chosen, chosen_word=chosen,
        rating=case.get("rating"),
    )
    grade = get_exercise(case["mode"]).grade(item, answer, scope)
    assert grade.credit == case["credit"]
    if "compared" in case:
        assert grade.compared_with == case["compared"]


@pytest.mark.parametrize(
    "exercise",
    [exercise for exercise in available_exercises() if exercise.expected_field == "reading" and not exercise.self_graded],
    ids=lambda exercise: exercise.key,
)
def test_a_reading_asked_for_never_reaches_the_learner(exercise):
    deck = fixture_deck()
    context = GeneratorContext(question_count=100, choice_count=4, language="cs")
    questions = exercise.generate(deck, context)
    assert questions
    for index, question in enumerate(questions):
        prompt = QuestionPublic.from_question(question, index).prompt
        assert prompt.reading == ""
        assert all(segment.ruby is None for segment in prompt.segments)
