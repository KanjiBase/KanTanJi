"""Show a word (tango), pick its meaning (imi) out of N options."""

from __future__ import annotations

from typing import ClassVar

from app.models.deck import Deck
from app.services.generators.base import (
    AnswerType,
    GeneratedQuestion,
    GeneratorContext,
    QuestionOption,
    lesson_lookup,
    new_question_id,
    usable_vocab,
)
from app.services.generators.similarity import pick_distractors


class TangoToImiGenerator:
    key: ClassVar[str] = "tango_to_imi"
    label: ClassVar[str] = "Word → meaning"
    description: ClassVar[str] = "Read the Japanese word and choose the correct meaning."
    answer_type: ClassVar[AnswerType] = "choice"

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]:
        rng = context.rng
        pool = usable_vocab(deck, context)
        language = context.language
        if len(pool) < 2:
            return []

        def meaning(item) -> str:
            return item.meaning_in(language)

        lesson_of = lesson_lookup(deck)
        prompts = rng.sample(pool, k=min(context.question_count, len(pool)))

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
