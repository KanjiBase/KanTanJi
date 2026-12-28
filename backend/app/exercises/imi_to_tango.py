"""Show a meaning (imi), pick the word (tango) out of N look-alikes."""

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
    usable_vocab,
)
from app.exercises.shared import classify_picked
from app.exercises.similarity import pick_distractors
from app.models.deck import Deck, VocabItem

if TYPE_CHECKING:
    from app.models.sync import PracticeAnswer
    from app.services.mistakes import Classified


class ImiToTango(Exercise):
    key: ClassVar[str] = "imi_to_tango"
    label: ClassVar[str] = "Meaning → word"
    description: ClassVar[str] = "Read the meaning and choose the word that says it."
    answer_type: ClassVar[AnswerType] = "choice"
    choice_field = "chosen_word"
    skill = "recall"
    expected_field = "word"

    def pool(self, deck: Deck, context: GeneratorContext) -> list[VocabItem]:
        """Every usable word. Words written in kana (ちょっと) are asked too; the
        look-alike rule gives them kana options, so the script does not give
        the answer away."""
        return usable_vocab(deck, context)

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]:
        rng = context.rng
        pool = self.pool(deck, context)
        language = context.language
        if len(pool) < 2:
            return []

        def meaning(item: VocabItem) -> str:
            return item.meaning_in(language)

        lesson_of = lesson_lookup(deck)
        prompts = pick_prompts(pool, context)

        questions: list[GeneratedQuestion] = []
        for prompt in prompts:
            # Look-alike words — shared kanji first. The guard in
            # pick_distractors matters most here: a word that also means this
            # would be a second right answer.
            picked = pick_distractors(
                prompt, pool, max(1, context.choice_count - 1), meaning, rng, lesson_of
            )
            if not picked:
                continue

            def option(item: VocabItem) -> QuestionOption:
                return QuestionOption(id=new_question_id(), text=item.surface, segments=item.segments)

            options = [option(prompt)]
            correct_option_id = options[0].id
            options += [option(item) for item in picked]
            rng.shuffle(options)
            questions.append(
                GeneratedQuestion(
                    id=new_question_id(),
                    prompt=prompt,
                    answer_type="choice",
                    prompt_kind="meaning",
                    prompt_meaning=meaning(prompt),
                    options=options,
                    correct_option_id=correct_option_id,
                )
            )
        return questions

    def grade(self, item: VocabItem, answer: PracticeAnswer, scope: GradeScope) -> Grade:
        # The options were words; the right one is written the same as the word
        # asked for. By surface, not by row: the same word listed under another
        # of its kanji is just as right.
        chosen = answer.chosen_word
        return Grade(FULL_CREDIT if chosen and chosen.strip() == item.surface else 0.0)

    def classify(
        self, item: VocabItem, answer: PracticeAnswer, grade: Grade, scope: GradeScope
    ) -> tuple[str, Classified]:
        given = (answer.chosen_word or "").strip()
        return given, classify_picked(item, scope.by_surface.get(given), grade)
