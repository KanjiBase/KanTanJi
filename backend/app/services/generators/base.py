"""Question generation contract.

A generator turns a deck into a list of questions. Adding a new exercise type
means writing one class here and registering it in ``registry.py``; nothing else
in the app changes.

Two answer types are supported:

``choice``
    The learner picks one of several options (see ``TangoToImiGenerator``).
``text``
    The learner types the answer, which is graded against ``expected_text``
    (see ``TangoToReadingGenerator``).
"""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from typing import ClassVar, Literal, Protocol, runtime_checkable

from app.models.deck import Deck, VocabItem
from app.services.kana import DiffCell

AnswerType = Literal["choice", "text"]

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


@dataclass
class GeneratedQuestion:
    """A question, its answer key (which stays server-side) and its answer state."""

    id: str
    prompt: VocabItem
    answer_type: AnswerType = "choice"

    # choice questions
    options: list[QuestionOption] = field(default_factory=list)
    correct_option_id: str | None = None

    # text questions
    expected_text: str | None = None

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
    """Everything a generator needs beyond the deck itself."""

    question_count: int
    choice_count: int
    rng: random.Random = field(default_factory=random.Random)


@runtime_checkable
class QuestionGenerator(Protocol):
    key: ClassVar[str]
    label: ClassVar[str]
    description: ClassVar[str]
    answer_type: ClassVar[AnswerType]

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]: ...


def new_question_id() -> str:
    return uuid.uuid4().hex[:12]


def usable_vocab(deck: Deck) -> list[VocabItem]:
    return [item for item in deck.vocab if item.imi and item.surface]
