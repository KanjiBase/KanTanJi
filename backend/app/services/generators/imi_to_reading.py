"""Show a meaning (imi), write the word in kana (reading).

The written counterpart of meaning → word, and the one way to practise
writing a word that has no kanji (ちょっと, テレビ): the word → reading exercise
cannot ask for it, because the answer would be on screen.

Every word with a typable reading is asked. A word with kanji is answered with
its reading, or with its kanji typed through an IME; a word whose meaning says
the same as the one asked (いち / ひとつ for "jedna") is also right, so a
learner is never marked wrong for knowing a synonym. Graded like the reading
exercise: one character off is still worth half.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, ClassVar

from app.models.deck import Deck, VocabItem
from app.services.generators.base import (
    AnswerType,
    GeneratedQuestion,
    GeneratorContext,
    new_question_id,
    usable_vocab,
)
from app.services.generators.similarity import meanings_too_close
from app.services.kana import contains_kanji, is_typable_word, optional_forms

if TYPE_CHECKING:  # answer_matching imports the generators package
    from app.services.answer_matching import AcceptedAnswer


def written_word_pool(deck: Deck, context: GeneratorContext) -> list[VocabItem]:
    """The words this exercise asks for: those a learner can type.

    Shared with the re-grading of synced sessions (``sync_service._eligible``)
    and mirrored by ``imiToReading`` on the device.
    """
    return [item for item in usable_vocab(deck, context) if is_typable_word(item.reading)]


def accepted_forms(
    prompt: VocabItem, pool: list[VocabItem], meaning: Callable[[VocabItem], str]
) -> list[AcceptedAnswer]:
    """Every answer that is right besides the prompt's reading.

    Its reading without an optional part (``みず`` for ``(お)みず``), its kanji
    spelling, then each word of the pool meaning (nearly) the same, by reading
    and by spelling — each both ways when it has an optional part. In pool
    order, so the device lists them the same way (``acceptedForms`` in
    ``frontend/src/offline/generators.ts``).
    """
    from app.services.answer_matching import AcceptedAnswer

    model, *shorter = optional_forms(prompt.reading)
    forms: list[str] = [*shorter]
    if contains_kanji(prompt.surface):
        forms.extend(optional_forms(prompt.surface))
    asked = meaning(prompt)
    for item in pool:
        if item.id == prompt.id or not meanings_too_close(meaning(item), asked):
            continue
        forms.extend(optional_forms(item.reading))
        if contains_kanji(item.surface):
            forms.extend(optional_forms(item.surface))
    unique = [form for form in dict.fromkeys(forms) if form != model]
    return [AcceptedAnswer(text=form) for form in unique]


class ImiToReadingGenerator:
    key: ClassVar[str] = "imi_to_reading"
    label: ClassVar[str] = "Meaning → word, written"
    description: ClassVar[str] = "Read the meaning and write the word in kana."
    answer_type: ClassVar[AnswerType] = "text"

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]:
        pool = written_word_pool(deck, context)
        if not pool:
            return []
        language = context.language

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
                expected_text=optional_forms(prompt.reading)[0],
                accepted_answers=accepted_forms(prompt, pool, meaning),
            )
            for prompt in prompts
        ]
