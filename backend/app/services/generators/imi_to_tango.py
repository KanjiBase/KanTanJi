"""Show a meaning (imi), pick the word (tango) out of N look-alikes."""

from __future__ import annotations

from typing import ClassVar

from app.models.deck import Deck, VocabItem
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


def meaning_to_word_pool(deck: Deck, context: GeneratorContext) -> list[VocabItem]:
    """The words this exercise asks for: every usable word.

    Words written in kana (ちょっと) are asked too; the look-alike rule gives
    them kana options, so the script does not give the answer away. Shared
    with the re-grading of synced sessions (``sync_service._eligible``) and
    mirrored by ``imiToTango`` on the device.
    """
    return usable_vocab(deck, context)


class ImiToTangoGenerator:
    key: ClassVar[str] = "imi_to_tango"
    label: ClassVar[str] = "Meaning → word"
    description: ClassVar[str] = "Read the meaning and choose the word that says it."
    answer_type: ClassVar[AnswerType] = "choice"

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]:
        rng = context.rng
        pool = meaning_to_word_pool(deck, context)
        language = context.language
        if len(pool) < 2:
            return []

        def meaning(item: VocabItem) -> str:
            return item.meaning_in(language)

        lesson_of = lesson_lookup(deck)
        prompts = rng.sample(pool, k=min(context.question_count, len(pool)))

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
