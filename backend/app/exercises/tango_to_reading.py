"""Show a word written with kanji, type its pronunciation in hiragana."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from app.exercises.base import (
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
from app.models.deck import Deck, VocabItem
from app.services.answer_matching import grade_word_reading, word_reading_answers, word_readings
from app.services.kana import contains_kanji, is_typable_reading, normalise_reading, optional_forms

if TYPE_CHECKING:
    from app.models.sync import PracticeAnswer
    from app.services.mistakes import Classified


class TangoToReading(Exercise):
    key: ClassVar[str] = "tango_to_reading"
    label: ClassVar[str] = "Word → reading"
    description: ClassVar[str] = "Write the pronunciation of the word in hiragana."
    answer_type: ClassVar[AnswerType] = "text"
    skill = "reading"
    expected_field = "reading"

    def pool(self, deck: Deck, context: GeneratorContext) -> list[VocabItem]:
        """Only words that actually have kanji to decode, and whose reading is
        pure kana -- some entries mix in katakana loanwords or punctuation,
        which would be unfair to type. A reading with an optional part,
        (お)みず, is right with it and without."""
        return [
            item
            for item in usable_vocab(deck, context)
            if contains_kanji(item.surface) and is_typable_reading(item.reading)
        ]

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]:
        pool = self.pool(deck, context)
        if not pool:
            return []

        language = context.language
        prompts = context.rng.sample(pool, k=min(context.question_count, len(pool)))
        questions: list[GeneratedQuestion] = []
        for prompt in prompts:
            # Only the word is shown, so a word written the same as another
            # (十分: じゅっぷん, じゅうぶん) is right read either way.
            readings = word_readings(prompt, deck.vocab, lambda item: item.meaning_in(language))
            model, accepted = word_reading_answers(readings)
            questions.append(
                GeneratedQuestion(
                    id=new_question_id(),
                    prompt=prompt,
                    answer_type="text",
                    expected_text=model,
                    accepted_answers=accepted,
                    readings=readings if len(readings) > 1 else [],
                )
            )
        return questions

    def grade(self, item: VocabItem, answer: PracticeAnswer, scope: GradeScope) -> Grade:
        typed = answer.text or ""
        if not normalise_reading(typed):
            return Grade(0.0, optional_forms(item.reading)[0])
        # The whole deck, not only the pool: the reading of any entry written
        # the same (十分: じゅっぷん, じゅうぶん) is right.
        grade = grade_word_reading(typed, word_readings(item, scope.deck.vocab, scope.meaning))
        return Grade(grade.credit, grade.compared_with)

    def classify(
        self, item: VocabItem, answer: PracticeAnswer, grade: Grade, scope: GradeScope
    ) -> tuple[str, Classified]:
        given = answer.text or ""
        return given, classify_written(item, given, grade, scope)
