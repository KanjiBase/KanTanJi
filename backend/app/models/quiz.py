"""A quiz being taken: its questions with their answer key, and what was answered so far."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.exercises.base import GeneratedQuestion
from app.models.curriculum import Step
from app.services.practice_payout import PayoutState


@dataclass
class PaperSection:
    """Questions of a paper that belong together, up to the next section."""

    title: str
    #: Position of its first question.
    start: int
    #: What is read or looked at with them.
    materials: list[Step] = field(default_factory=list)


@dataclass
class QuizSession:
    id: str
    deck_id: str
    deck_title: str
    mode: str
    owner_id: str | None
    questions: list[GeneratedQuestion]
    bamboo_awarded: int = 0
    #: Set when this session is an attempt at a piece of homework, so the
    #: result can be handed back to the teacher when it finishes.
    assignment_id: str | None = None
    #: The part of that homework.
    part_id: str | None = None
    #: Of a paper: at least one. None for an exercise.
    sections: list[PaperSection] = field(default_factory=list)
    #: The language its meanings are shown in (``None`` = the primary one).
    language: str | None = None
    #: Set when a test is being sat directly, outside homework. Exactly one of
    #: these two is ever set.
    test_id: str | None = None
    #: Guards the one-shot "you practised" signal to the garden.
    practice_recorded: bool = False
    #: Practice only: right and wrong answers in a row, for what each pays.
    payout: PayoutState = field(default_factory=PayoutState)
    #: Practice only: what the answers so far count for, before the session's
    #: zero floor — mistakes can make it negative, the payout never is.
    payout_total: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def answered_count(self) -> int:
        return sum(1 for question in self.questions if question.is_answered)

    @property
    def correct_count(self) -> int:
        return sum(1 for question in self.questions if question.is_correct)

    @property
    def score(self) -> float:
        return sum(question.score for question in self.questions)

    @property
    def max_score(self) -> float:
        return sum(question.points for question in self.questions)

    @property
    def is_finished(self) -> bool:
        return self.answered_count == len(self.questions)

    def question(self, question_id: str) -> GeneratedQuestion | None:
        return next((q for q in self.questions if q.id == question_id), None)
