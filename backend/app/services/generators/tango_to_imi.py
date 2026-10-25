"""Show a word (tango), pick its meaning (imi) out of N options."""

from __future__ import annotations

from typing import ClassVar

from app.models.deck import Deck, VocabItem
from app.services.generators.base import (
    AnswerType,
    GeneratedQuestion,
    GeneratorContext,
    QuestionOption,
    new_question_id,
    usable_vocab,
)


def _normalise(meaning: str) -> str:
    """Key used to detect meanings that would make an option indistinguishable."""
    return " ".join(meaning.lower().split())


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

        # One representative per distinct meaning, so distractors can never be
        # a second correct answer.
        by_meaning: dict[str, list[VocabItem]] = {}
        for item in pool:
            by_meaning.setdefault(_normalise(item.meaning_in(language)), []).append(item)

        choice_count = max(2, min(context.choice_count, len(by_meaning)))
        prompts = rng.sample(pool, k=min(context.question_count, len(pool)))

        return [
            self._build_question(prompt, by_meaning, choice_count, rng, language) for prompt in prompts
        ]

    def _build_question(
        self,
        prompt: VocabItem,
        by_meaning: dict[str, list[VocabItem]],
        choice_count: int,
        rng,
        language: str | None = None,
    ) -> GeneratedQuestion:
        correct_key = _normalise(prompt.meaning_in(language))
        distractor_keys = [key for key in by_meaning if key != correct_key]
        picked = rng.sample(distractor_keys, k=min(choice_count - 1, len(distractor_keys)))

        options = [QuestionOption(id=new_question_id(), text=prompt.meaning_in(language))]
        correct_option_id = options[0].id
        for key in picked:
            options.append(
                QuestionOption(id=new_question_id(), text=by_meaning[key][0].meaning_in(language))
            )

        rng.shuffle(options)
        return GeneratedQuestion(
            id=new_question_id(),
            prompt=prompt,
            answer_type="choice",
            options=options,
            correct_option_id=correct_option_id,
        )
