"""Flash cards: look, turn it over, say how well you knew it.

The device deals and shows them (``frontend/src/lib/today.ts``), so there is
nothing to generate here. What the learner says is taken at its word and only
moves the schedule (``Exercise.self_graded``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.exercises.base import Exercise, GeneratedQuestion, GeneratorContext, Grade, GradeScope, usable_vocab
from app.exercises.items import Item, KanjiItem
from app.models.deck import Deck
from app.services.fsrs import CREDIT
from app.services.mistakes import Classified

if TYPE_CHECKING:
    from app.models.sync import PracticeAnswer


def usable_kanji(deck: Deck, context: GeneratorContext) -> list[KanjiItem]:
    """The kanji a card may show: those chosen, with a meaning in the chosen
    language. A choice of words, by hand or by tag, is of no kanji."""
    chosen = context.words
    if chosen.word_ids or chosen.labels:
        return []
    kanji = (
        KanjiItem(entry)
        for entry in deck.entries
        if entry.kanji
        and (not chosen.lesson_keys or entry.lesson in chosen.lesson_keys)
        and (not chosen.characters or entry.kanji in chosen.characters)
    )
    return [item for item in kanji if item.meaning_in(context.language)]


class CardExercise(Exercise):
    answer_type = "card"
    item_types = ("word", "kanji")
    homework = False
    self_graded = True

    def pool(self, deck: Deck, context: GeneratorContext) -> list[Item]:
        return [*usable_kanji(deck, context), *usable_vocab(deck, context)]

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]:
        raise NotImplementedError("Flash cards are dealt by the device.")

    def grade(self, item: Item, answer: PracticeAnswer, scope: GradeScope) -> Grade:
        return Grade(CREDIT[answer.rating])

    def classify(self, item: Item, answer: PracticeAnswer, grade: Grade, scope: GradeScope) -> tuple[str, Classified]:
        return answer.rating, Classified()


class DrawKanji(CardExercise):
    """Write a kanji from its meaning. The device compares the strokes to help
    along the way; how well it went, the learner says."""

    key = "draw_kanji"
    label = "Draw kanji"
    description = "See the meaning, write the kanji stroke by stroke."
    skill = "writing"
    item_types = ("kanji",)
    expected_field = "word"

    def pool(self, deck: Deck, context: GeneratorContext) -> list[Item]:
        return usable_kanji(deck, context)


class CardMeaning(CardExercise):
    key = "card_meaning"
    label = "Flash cards: meaning"
    description = "See the word or kanji, recall its meaning and reading."
    skill = "meaning"
    expected_field = "meaning"


class CardRecall(CardExercise):
    key = "card_recall"
    label = "Flash cards: recall"
    description = "See the meaning, recall the word or kanji."
    skill = "recall"
    expected_field = "word"
