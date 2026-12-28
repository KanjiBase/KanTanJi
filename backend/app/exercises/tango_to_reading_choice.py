"""Show a word written with kanji, pick its reading out of N options."""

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
)
from app.exercises.shared import classify_written
from app.exercises.similarity import pick_reading_distractors
from app.exercises.tango_to_reading import TangoToReading
from app.models.deck import Deck, VocabItem
from app.services.answer_matching import grade_word_reading, word_readings

if TYPE_CHECKING:
    from app.models.sync import PracticeAnswer
    from app.services.mistakes import Classified


class TangoToReadingChoice(Exercise):
    key: ClassVar[str] = "tango_to_reading_choice"
    label: ClassVar[str] = "Word → reading (choice)"
    description: ClassVar[str] = "Read the word and choose how it is pronounced."
    answer_type: ClassVar[AnswerType] = "choice"
    choice_field = "text"
    skill = "reading"
    expected_field = "reading"

    def pool(self, deck: Deck, context: GeneratorContext) -> list[VocabItem]:
        """The words typing the reading asks for: they have kanji to decode."""
        return TangoToReading().pool(deck, context)

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]:
        rng = context.rng
        pool = self.pool(deck, context)
        if len(pool) < 2:
            return []
        language = context.language
        lesson_of = lesson_lookup(deck)
        prompts = pick_prompts(pool, context)

        questions: list[GeneratedQuestion] = []
        for prompt in prompts:
            # Every reading of every entry written the same is right (十分), so
            # none of them may be a wrong option.
            readings = word_readings(prompt, deck.vocab, lambda item: item.meaning_in(language))
            right = [form for reading in readings for form in reading.forms]
            picked = pick_reading_distractors(
                prompt, pool, max(1, context.choice_count - 1), right, rng, lesson_of
            )
            if not picked:
                continue
            options = [QuestionOption(id=new_question_id(), text=readings[0].forms[0])]
            correct_option_id = options[0].id
            options += [QuestionOption(id=new_question_id(), text=reading) for reading in picked]
            rng.shuffle(options)
            questions.append(
                GeneratedQuestion(
                    id=new_question_id(),
                    prompt=prompt,
                    answer_type="choice",
                    prompt_kind="written",
                    options=options,
                    correct_option_id=correct_option_id,
                )
            )
        return questions

    def grade(self, item: VocabItem, answer: PracticeAnswer, scope: GradeScope) -> Grade:
        # The reading picked is sent as text. A pick is right or wrong: an
        # option one kana off is a wrong option, not a typo.
        grade = grade_word_reading(answer.text or "", word_readings(item, scope.deck.vocab, scope.meaning))
        return Grade(FULL_CREDIT if grade.credit >= FULL_CREDIT else 0.0, grade.compared_with)

    def classify(
        self, item: VocabItem, answer: PracticeAnswer, grade: Grade, scope: GradeScope
    ) -> tuple[str, Classified]:
        given = answer.text or ""
        return given, classify_written(item, given, grade, scope)
