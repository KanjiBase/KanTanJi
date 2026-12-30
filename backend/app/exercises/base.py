"""What an exercise is.

An exercise says which words of a deck it asks, turns them into questions,
grades an answer a device sends, and tells what kind of mistake it was. A new
one is a module here with a line in ``registry.py``, and its twin in
``frontend/src/exercises/``; the rest of the app asks the registry.

Three answer types are supported:

``choice``
    The learner picks one of several options (see ``TangoToImi``).
``text``
    The learner types the answer, which is graded against ``expected_text``
    (see ``TangoToReading``).
``card``
    The learner turns a flash card over and says how well they knew it (see
    ``cards.py``).
"""

from __future__ import annotations

import random
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, Callable, ClassVar, Literal, Mapping, Sequence

from app.exercises.items import Item, ItemType
from app.models.deck import Deck, RubySegment, VocabItem
from app.models.quiz_answer import AcceptedAnswer, WordReading
from app.models.selection import WordSelection
from app.services.kana import DiffCell

if TYPE_CHECKING:  # these import this module
    from app.models.sync import PracticeAnswer
    from app.services.mistakes import Classified

AnswerType = Literal["choice", "text", "card"]
#: What an exercise trains. Exercises of one skill share an item's progress.
Skill = Literal["meaning", "reading", "recall", "writing"]

#: Full credit, and the partial credit given when the answer is one character off.
FULL_CREDIT = 1.0
PARTIAL_CREDIT = 0.5


def credit_for(distance: int) -> float:
    """Credit for a typed reading that is ``distance`` edits from the answer.

    Exactly one character off -- a substitution, a missing kana or one too many
    -- still earns half a point. Shared by live grading and by the re-grading of
    sessions a device played offline, so the two cannot disagree.
    """
    return FULL_CREDIT if distance == 0 else PARTIAL_CREDIT if distance == 1 else 0.0


@dataclass
class QuestionOption:
    id: str
    text: str
    #: Furigana for an option that is a Japanese word (meaning → word), shown
    #: once the question has been answered.
    segments: list[RubySegment] | None = None
    #: A teacher's test: why this option is wrong. Server-side only until the
    #: paper is in (``OptionPublic`` has no such field).
    note: str = ""


@dataclass
class GeneratedQuestion:
    """A question, its answer key (which stays server-side) and its answer state."""

    id: str
    prompt: VocabItem
    answer_type: AnswerType = "choice"
    #: What the learner is shown: the word (``word``); the word as written
    #: without its reading or furigana (``written``), when the reading is the
    #: answer; or only its meaning (``meaning``, for meaning → word), in which
    #: case the word is the answer and must stay hidden.
    prompt_kind: Literal["word", "written", "meaning"] = "word"
    #: The meaning shown, for a ``meaning`` prompt.
    prompt_meaning: str | None = None

    # choice questions
    options: list[QuestionOption] = field(default_factory=list)
    correct_option_id: str | None = None

    # text questions
    expected_text: str | None = None
    #: A teacher's typed question may accept more than the model answer: its
    #: kana form, and further answers, plain or regular expressions.
    kana_answer: str | None = None
    accepted_answers: list[AcceptedAnswer] = field(default_factory=list)
    #: How the answer is typed: ``kana`` turns romaji into kana as you type;
    #: ``text`` is a plain box, for answers in Latin letters.
    typed_input: Literal["kana", "text"] = "kana"
    #: Word → reading, for a word written the same as another in the deck:
    #: every reading, the word's own first (十分: じゅっぷん, じゅうぶん). All
    #: are right, and all are shown once it is answered. Empty otherwise.
    readings: list[WordReading] = field(default_factory=list)

    #: What the question is worth. Generated exercises use 1; a teacher can
    #: weight the questions in a hand-written test.
    points: float = 1.0

    # answer state
    answered: bool = False
    answered_option_id: str | None = None
    answered_text: str | None = None
    #: How well it was answered, independent of weighting: 1, 0.5 or 0.
    credit: float = 0.0
    diff: list[DiffCell] = field(default_factory=list)
    #: The right answer shown after a typed answer is graded: the accepted
    #: form it was compared with. ``None`` means the model answer.
    shown_answer: str | None = None

    @property
    def score(self) -> float:
        """Credit scaled by what the question is worth."""
        return self.credit * self.points

    @property
    def is_answered(self) -> bool:
        return self.answered

    @property
    def is_correct(self) -> bool:
        return self.credit >= FULL_CREDIT

    @property
    def is_partially_correct(self) -> bool:
        return 0 < self.credit < FULL_CREDIT


@dataclass
class GeneratorContext:
    """Everything an exercise needs beyond the deck itself."""

    question_count: int = 0
    choice_count: int = 0
    rng: random.Random = field(default_factory=random.Random)
    #: Which of the deck's words to draw from.
    words: WordSelection = field(default_factory=WordSelection)
    #: Which language's meaning to ask with. ``None`` = the primary one.
    language: str | None = None
    #: The exercise's own switches (``Exercise.options``) that are on.
    options: Mapping[str, bool] = field(default_factory=dict)
    #: Ask about these words (their rows), in this order, rather than a random
    #: draw: a game asks about the item it needs. Ones not in the pool are skipped.
    prompts: Sequence[str] | None = None


@dataclass(frozen=True)
class Grade:
    credit: float
    #: The form a typed answer was compared with, which tells what kind of
    #: mistake it was; ``None`` for a choice.
    compared_with: str | None = None


@dataclass
class GradeScope:
    """What an answer from a device is graded against."""

    deck: Deck
    #: The words the exercise could have asked (``Exercise.pool``).
    pool: Sequence[Item]
    context: GeneratorContext

    def meaning(self, item: Item) -> str:
        return item.meaning_in(self.context.language)

    @cached_property
    def by_surface(self) -> dict[str, VocabItem]:
        words: dict[str, VocabItem] = {}
        for word in self.deck.vocab:
            words.setdefault(word.surface, word)
        return words

    @cached_property
    def by_meaning(self) -> dict[str, VocabItem]:
        words: dict[str, VocabItem] = {}
        for word in self.deck.vocab:
            words.setdefault(same_meaning_key(self.meaning(word)), word)
        return words

    @cached_property
    def kanji_readings(self) -> dict[str, list[str]]:
        return {
            entry.kanji: [*entry.onyomi, *entry.kunyomi] for entry in self.deck.entries if entry.kanji
        }


class Exercise(ABC):
    key: ClassVar[str]
    label: ClassVar[str]
    description: ClassVar[str]
    answer_type: ClassVar[AnswerType]
    skill: ClassVar[Skill]
    #: Which part of the word is the answer, for showing what was expected.
    expected_field: ClassVar[Literal["meaning", "word", "reading"]]
    item_types: ClassVar[tuple[ItemType, ...]] = ("word",)
    #: Switches the learner may turn on, by key.
    options: ClassVar[tuple[str, ...]] = ()
    #: Whether a device plays it on its own and hands it in later.
    offline: ClassVar[bool] = True
    #: Whether a teacher may set it.
    homework: ClassVar[bool] = True
    #: A choice exercise: the field of ``PracticeAnswer`` the picked option's
    #: text goes in, as the device sends it.
    choice_field: ClassVar[Literal["chosen_meaning", "chosen_word", "text"] | None] = None
    #: Whether the learner marks it themselves. Such an answer moves the
    #: schedule and nothing that says how good somebody is: no accuracy, no
    #: collectible card, no step of a class.
    self_graded: ClassVar[bool] = False

    @abstractmethod
    def pool(self, deck: Deck, context: GeneratorContext) -> Sequence[Item]:
        """The words (or kanji) it asks: what questions are made of, and what a session
        a device played is checked against."""

    @abstractmethod
    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]: ...

    @abstractmethod
    def grade(self, item: Item, answer: PracticeAnswer, scope: GradeScope) -> Grade: ...

    @abstractmethod
    def classify(
        self, item: Item, answer: PracticeAnswer, grade: Grade, scope: GradeScope
    ) -> tuple[str, Classified]:
        """What was given, as text, and what kind of mistake it was."""


def pick_prompts(pool: Sequence[VocabItem], context: GeneratorContext) -> list[VocabItem]:
    """The words to ask about: those named in ``context.prompts``, or a random draw."""
    if context.prompts is not None:
        by_id = {item.id: item for item in pool}
        return [by_id[wanted] for wanted in dict.fromkeys(context.prompts) if wanted in by_id]
    return context.rng.sample(list(pool), k=min(context.question_count, len(pool)))


def same_meaning_key(value: str) -> str:
    """Meanings are compared by this: case and spacing ignored."""
    return " ".join(value.lower().split())


def new_question_id() -> str:
    return uuid.uuid4().hex[:12]


def usable_vocab(deck: Deck, context: GeneratorContext | None = None) -> list[VocabItem]:
    """The words an exercise may ask about.

    The same rule the device applies (``deckVocab`` in
    ``frontend/src/offline/generators.ts``): among those chosen, and with a
    meaning in the chosen language.
    """
    language = context.language if context else None
    pool = deck.vocab_in(context.words) if context else deck.vocab
    return [item for item in pool if item.meaning_in(language) and item.surface]


def lesson_lookup(deck: Deck) -> Callable[[VocabItem], str | None]:
    """Which lesson each word is taught in (``None`` in a deck without lessons)."""
    lessons = {item.id: entry.lesson_of(item) for entry in deck.entries for item in entry.vocab}
    return lambda item: lessons.get(item.id)
