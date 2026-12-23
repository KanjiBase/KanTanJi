"""Show a meaning (imi), write the word in kana (reading).

The written counterpart of meaning → word, and the one way to practise
writing a word that has no kanji (ちょっと, テレビ): the word → reading exercise
cannot ask for it, because the answer would be on screen.

Every word with a typable reading is asked. A word with kanji is answered with
its reading, or with its kanji typed through an IME; a word whose meaning says
the same as the one asked (いち / ひとつ for "jedna") is also right, so a
learner is never marked wrong for knowing a synonym. Graded like the reading
exercise: one character off is still worth half.

The learner may ask for kanji (``require_kanji``): a word written with kanji
must then be typed as it is written, through an IME, and its reading no longer
counts; a synonym counts only by its kanji spelling. A word written without
kanji is asked in kana either way.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, ClassVar

from app.exercises.base import (
    FULL_CREDIT,
    AnswerType,
    Exercise,
    GeneratedQuestion,
    GeneratorContext,
    Grade,
    GradeScope,
    new_question_id,
    usable_vocab,
)
from app.exercises.shared import classify_written
from app.exercises.similarity import meanings_too_close
from app.models.deck import Deck, VocabItem
from app.models.quiz_answer import AcceptedAnswer
from app.services.answer_matching import grade_typed
from app.services.kana import contains_kanji, is_typable_word, normalise_reading, optional_forms

if TYPE_CHECKING:
    from app.models.sync import PracticeAnswer
    from app.services.mistakes import Classified

#: Asks for the kanji of a word that has them; its reading no longer counts.
REQUIRE_KANJI = "require_kanji"


def _written_forms(item: VocabItem) -> list[str]:
    """How a word is written: its kanji spelling, or its kana for a word without."""
    return optional_forms(item.surface if contains_kanji(item.surface) else item.reading)


def written_model(prompt: VocabItem, *, require_kanji: bool = False) -> str:
    """The answer shown as the model: the reading, or with ``require_kanji``
    the word as it is written. ``(お)みず`` gives the full form."""
    return (_written_forms(prompt) if require_kanji else optional_forms(prompt.reading))[0]


def accepted_forms(
    prompt: VocabItem,
    pool: list[VocabItem],
    meaning: Callable[[VocabItem], str],
    *,
    require_kanji: bool = False,
) -> list[AcceptedAnswer]:
    """Every answer that is right besides the model (``written_model``).

    Its reading without an optional part (``みず`` for ``(お)みず``), its kanji
    spelling, then each word of the pool meaning (nearly) the same, by reading
    and by spelling — each both ways when it has an optional part. With
    ``require_kanji``, only kanji spellings: the word's, and each synonym's
    that has kanji (a synonym written in kana, がくせい beside 学生, would let
    the reading in). In pool order, so
    the device lists them the same way (``acceptedForms`` in
    ``frontend/src/exercises/imi_to_reading``).
    """
    # A word written without kanji is asked in kana either way, synonyms and all.
    require_kanji = require_kanji and contains_kanji(prompt.surface)

    def forms_of(item: VocabItem) -> list[str]:
        if require_kanji:
            return optional_forms(item.surface) if contains_kanji(item.surface) else []
        return [
            *optional_forms(item.reading),
            *(optional_forms(item.surface) if contains_kanji(item.surface) else []),
        ]

    model = written_model(prompt, require_kanji=require_kanji)
    forms: list[str] = forms_of(prompt)
    asked = meaning(prompt)
    for item in pool:
        if item.id == prompt.id or not meanings_too_close(meaning(item), asked):
            continue
        forms.extend(forms_of(item))
    unique = [form for form in dict.fromkeys(forms) if form != model]
    return [AcceptedAnswer(text=form) for form in unique]


class ImiToReading(Exercise):
    key: ClassVar[str] = "imi_to_reading"
    label: ClassVar[str] = "Meaning → word, written"
    description: ClassVar[str] = "Read the meaning and write the word in kana."
    answer_type: ClassVar[AnswerType] = "text"
    skill = "recall"
    expected_field = "reading"
    options = (REQUIRE_KANJI,)

    def pool(self, deck: Deck, context: GeneratorContext) -> list[VocabItem]:
        """The words a learner can type."""
        return [item for item in usable_vocab(deck, context) if is_typable_word(item.reading)]

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]:
        pool = self.pool(deck, context)
        if not pool:
            return []
        language = context.language
        require_kanji = context.options.get(REQUIRE_KANJI, False)

        def meaning(item: VocabItem) -> str:
            return item.meaning_in(language)

        prompts = context.rng.sample(pool, k=min(context.question_count, len(pool)))
        return [
            GeneratedQuestion(
                id=new_question_id(),
                prompt=prompt,
                answer_type="text",
                # The word is the answer, so only its meaning is shown.
                prompt_kind="meaning",
                prompt_meaning=meaning(prompt),
                # (お)みず: the full form; みず is among the accepted ones.
                expected_text=written_model(prompt, require_kanji=require_kanji),
                accepted_answers=accepted_forms(
                    prompt, pool, meaning, require_kanji=require_kanji
                ),
            )
            for prompt in prompts
        ]

    def grade(self, item: VocabItem, answer: PracticeAnswer, scope: GradeScope) -> Grade:
        typed = answer.text or ""
        require_kanji = scope.context.options.get(REQUIRE_KANJI, False)
        model = written_model(item, require_kanji=require_kanji)
        if not normalise_reading(typed):
            return Grade(0.0, model)
        accepted = accepted_forms(item, scope.pool, scope.meaning, require_kanji=require_kanji)
        grade = grade_typed(typed, model, accepted=accepted)
        # With kanji asked for, an answer with none is not "one character off"
        # (め for 目): unless it is an accepted form outright, it earns nothing,
        # compared with the word as written (as the device shows it).
        if (
            require_kanji
            and contains_kanji(item.surface)
            and grade.credit < FULL_CREDIT
            and not contains_kanji(typed)
        ):
            return Grade(0.0, model)
        return Grade(grade.credit, grade.compared_with)

    def classify(
        self, item: VocabItem, answer: PracticeAnswer, grade: Grade, scope: GradeScope
    ) -> tuple[str, Classified]:
        given = answer.text or ""
        return given, classify_written(item, given, grade, scope)
