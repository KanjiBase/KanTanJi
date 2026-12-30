"""Show a word (tango), pick its meaning (imi) out of N options."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from app.exercises.base import (
    pick_prompts,
    FULL_CREDIT,
    AnswerType,
    Exercise,
    GeneratedQuestion,
    GeneratorContext,
    Grade,
    GradeScope,
    QuestionOption,
    lesson_lookup,
    new_question_id,
    same_meaning_key,
    usable_vocab,
)
from app.exercises.shared import classify_picked
from app.exercises.similarity import pick_distractors
from app.models.deck import Deck, VocabItem

if TYPE_CHECKING:
    from app.models.sync import PracticeAnswer
    from app.services.mistakes import Classified


class TangoToImi(Exercise):
    key: ClassVar[str] = "tango_to_imi"
    label: ClassVar[str] = "Word → meaning"
    description: ClassVar[str] = "Read the Japanese word and choose the correct meaning."
    answer_type: ClassVar[AnswerType] = "choice"
    choice_field = "chosen_meaning"
    skill = "meaning"
    expected_field = "meaning"

    def pool(self, deck: Deck, context: GeneratorContext) -> list[VocabItem]:
        return usable_vocab(deck, context)

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]:
        rng = context.rng
        pool = self.pool(deck, context)
        language = context.language
        if len(pool) < 2:
            return []

        def meaning(item) -> str:
            return item.meaning_in(language)

        lesson_of = lesson_lookup(deck)
        prompts = pick_prompts(pool, context)

        questions: list[GeneratedQuestion] = []
        for prompt in prompts:
            # The words most easily mistaken for this one (see similarity.py);
            # none of them can mean the same, so there is one right answer.
            picked = pick_distractors(
                prompt, pool, max(1, context.choice_count - 1), meaning, rng, lesson_of
            )
            if not picked:
                continue

            options = [QuestionOption(id=new_question_id(), text=meaning(prompt))]
            correct_option_id = options[0].id
            options += [QuestionOption(id=new_question_id(), text=meaning(item)) for item in picked]
            rng.shuffle(options)
            questions.append(
                GeneratedQuestion(
                    id=new_question_id(),
                    prompt=prompt,
                    answer_type="choice",
                    options=options,
                    correct_option_id=correct_option_id,
                )
            )
        return questions

    def grade(self, item: VocabItem, answer: PracticeAnswer, scope: GradeScope) -> Grade:
        # The options were meanings, in the language the learner chose; one is
        # right exactly when it means the same as the word. Compared the way
        # the options are kept distinct.
        chosen = answer.chosen_meaning
        right = chosen and same_meaning_key(chosen) == same_meaning_key(scope.meaning(item))
        return Grade(FULL_CREDIT if right else 0.0)

    def classify(
        self, item: VocabItem, answer: PracticeAnswer, grade: Grade, scope: GradeScope
    ) -> tuple[str, Classified]:
        given = (answer.chosen_meaning or "").strip()
        return given, classify_picked(item, scope.by_meaning.get(same_meaning_key(given)), grade)
