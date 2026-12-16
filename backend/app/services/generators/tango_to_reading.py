"""Show a word written with kanji, type its pronunciation in hiragana."""

from __future__ import annotations

from typing import ClassVar

from app.models.deck import Deck
from app.services.generators.base import (
    AnswerType,
    GeneratedQuestion,
    GeneratorContext,
    new_question_id,
    usable_vocab,
)
from app.services.kana import contains_kanji, is_typable_reading


class TangoToReadingGenerator:
    key: ClassVar[str] = "tango_to_reading"
    label: ClassVar[str] = "Word → reading"
    description: ClassVar[str] = "Write the pronunciation of the word in hiragana."
    answer_type: ClassVar[AnswerType] = "text"

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]:
        # answer_matching imports the generators package.
        from app.services.answer_matching import word_reading_answers, word_readings

        # Only words that actually have kanji to decode, and whose reading is
        # pure kana -- some entries mix in katakana loanwords or punctuation,
        # which would be unfair to type. A reading with an optional part,
        # (お)みず, is right with it and without.
        pool = [
            item
            for item in usable_vocab(deck, context)
            if contains_kanji(item.surface) and is_typable_reading(item.reading)
        ]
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
