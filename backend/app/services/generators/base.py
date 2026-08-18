"""Question generation contract.

A generator turns a deck into a list of multiple-choice questions. Adding a new
exercise type (imi -> tango, kanji -> reading, ...) means writing one class here
and registering it in ``registry.py``; nothing else in the app changes.
"""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from typing import ClassVar, Protocol, runtime_checkable

from app.models.deck import Deck, VocabItem


@dataclass
class QuestionOption:
    id: str
    text: str


@dataclass
class GeneratedQuestion:
    """A question plus the answer key, which stays server-side."""

    id: str
    prompt: VocabItem
    options: list[QuestionOption]
    correct_option_id: str
    answered_option_id: str | None = None

    @property
    def is_answered(self) -> bool:
        return self.answered_option_id is not None

    @property
    def is_correct(self) -> bool:
        return self.answered_option_id == self.correct_option_id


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

    def generate(self, deck: Deck, context: GeneratorContext) -> list[GeneratedQuestion]: ...


def new_question_id() -> str:
    return uuid.uuid4().hex[:12]
