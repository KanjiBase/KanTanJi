"""Quiz session lifecycle: create -> answer question by question -> summary.

Sessions live in memory in a process-wide store; only the results that matter
(bamboo) are written to the database. Replacing ``InMemorySessionStore`` with a
persistent one is the only change needed to survive a restart.
"""

from __future__ import annotations

import random
import threading
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol

from app.core.config import Settings
from app.db import models
from app.exercises.base import FULL_CREDIT, GeneratedQuestion, GeneratorContext, QuestionOption
from app.exercises.registry import DEFAULT_MODE, get_exercise
from app.models.curriculum import Step
from app.models.deck import RubySegment, VocabItem
from app.models.selection import WordSelection
from app.services.answer_matching import AcceptedAnswer, grade_typed, typed_input_for
from app.services.deck_catalog import DeckCatalog
from app.services.kana import normalise_reading
from app.services.practice_payout import PayoutRules, PayoutState, step
from app.steps.registry import get_kind, shown


#: `mode` of a session built from a teacher's stored questions.
TEST_MODE = "test"


class QuizError(Exception):
    """Raised when a quiz cannot be created or answered."""


class RewardSink(Protocol):
    """Anything that can turn a score into a currency reward.

    Implemented by ``GardenService``; kept as a protocol so the quiz side does
    not depend on the minigame.
    """

    async def award_bamboo(self, user_id: str, score: float) -> int: ...

    def payout_rules(self) -> PayoutRules:
        """What practice pays per answer: the combo and the penalties."""
        ...

    async def apply_bamboo(self, user_id: str, delta: int) -> int:
        """Add (or take) bamboo, never below zero; returns the new balance."""
        ...

    async def balance(self, user_id: str) -> int: ...

    async def record_practice(self, user_id: str) -> None:
        """Called once when a session is finished, however well it went.

        Separate from the bamboo award because they answer different questions:
        bamboo is "how well did you do", this is "did you turn up". The garden
        uses it to decide whether it is being looked after.
        """
        ...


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


class InMemorySessionStore:
    def __init__(self, max_sessions: int = 500) -> None:
        self._sessions: dict[str, QuizSession] = {}
        self._lock = threading.Lock()
        self._max_sessions = max_sessions

    def add(self, session: QuizSession) -> None:
        with self._lock:
            if len(self._sessions) >= self._max_sessions:
                oldest = min(self._sessions.values(), key=lambda s: s.created_at)
                self._sessions.pop(oldest.id, None)
            self._sessions[session.id] = session

    def get(self, session_id: str) -> QuizSession | None:
        return self._sessions.get(session_id)


#: Shared across requests: the store outlives any one database session.
SESSION_STORE = InMemorySessionStore()


class QuizService:
    def __init__(
        self,
        decks: DeckCatalog,
        settings: Settings,
        rewards: RewardSink | None = None,
        store: InMemorySessionStore | None = None,
    ) -> None:
        self._decks = decks
        self._settings = settings
        self._rewards = rewards
        self._store = store or SESSION_STORE

    async def create_session(
        self,
        deck_id: str,
        *,
        mode: str = DEFAULT_MODE,
        question_count: int | None = None,
        choice_count: int | None = None,
        owner_id: str | None = None,
        assignment_id: str | None = None,
        part_id: str | None = None,
        words: WordSelection | None = None,
        options: dict[str, bool] | None = None,
        language: str | None = None,
        seed: int | None = None,
    ) -> QuizSession:
        # Custom decks belong to their owner, so resolution needs the user.
        deck = await self._decks.resolve(deck_id, owner_id)
        if deck is None:
            raise QuizError("That deck was not found.")

        exercise = get_exercise(mode)
        if exercise is None:
            raise QuizError(f"Unknown quiz mode '{mode}'.")

        context = GeneratorContext(
            question_count=min(
                question_count or self._settings.default_question_count,
                self._settings.max_question_count,
            ),
            choice_count=choice_count or self._settings.default_choice_count,
            rng=random.Random(seed),
            words=words or WordSelection(),
            options=options or {},
            language=language,
        )
        questions = exercise.generate(deck, context)
        if not questions:
            raise QuizError("That deck does not contain enough words for this exercise.")

        session = QuizSession(
            id=uuid.uuid4().hex,
            deck_id=deck.id,
            deck_title=deck.title,
            mode=mode,
            owner_id=owner_id,
            questions=questions,
            assignment_id=assignment_id,
            part_id=part_id,
            language=language,
        )
        self._store.add(session)
        return session

    async def create_paper_session(
        self,
        title: str,
        parts: Sequence[models.Step],
        *,
        paper_id: str = "",
        owner_id: str | None = None,
        assignment_id: str | None = None,
        part_id: str | None = None,
        test_id: str | None = None,
        shuffle: bool = True,
    ) -> QuizSession:
        """Turn a teacher's stored questions into a session.

        The questions are fixed rather than generated, so everyone sits the same
        paper; only the order of the options is shuffled. What is read or looked
        at goes with the questions after it. ``paper_id``: the test it is, for
        the statistics; questions set as homework are none.
        """
        rng = random.Random()
        questions: list[GeneratedQuestion] = []
        sections: list[PaperSection] = []
        rows: list[models.TestQuestion] = []
        materials: list[Step] = []
        for part in parts:
            if part.questions:
                sections.append(PaperSection(part.title, len(rows), materials))
                rows += part.questions
                materials = []
            elif not get_kind(part.kind).asks:
                materials.append(shown(part))
        if sections:
            sections[-1].materials += materials

        for row in rows:
            answer_type = row.answer_type.value
            options: list[QuestionOption] = []
            correct_option_id: str | None = None

            if answer_type == "choice":
                for option in row.options:
                    options.append(QuestionOption(id=str(option.id), text=option.text, note=option.note))
                    if option.is_correct and correct_option_id is None:
                        correct_option_id = str(option.id)
                if shuffle:
                    rng.shuffle(options)

            questions.append(
                GeneratedQuestion(
                    id=str(row.id),
                    # A written question has no vocabulary row behind it, so the
                    # prompt stands in for one.
                    prompt=VocabItem(
                        id=str(row.id),
                        deck_id="",
                        kanji="",
                        tango_raw=row.prompt,
                        surface=row.prompt,
                        reading="",
                        segments=[RubySegment(text=row.prompt)],
                        imi=row.prompt_note,
                    ),
                    answer_type=answer_type,
                    options=options,
                    correct_option_id=correct_option_id,
                    expected_text=row.expected_text,
                    kana_answer=row.kana_answer,
                    accepted_answers=[
                        AcceptedAnswer(text=item["text"], is_pattern=bool(item.get("is_pattern")))
                        for item in row.accepted_answers or []
                    ],
                    typed_input=typed_input_for(row.expected_text or ""),
                    points=row.points,
                )
            )

        if not questions:
            raise QuizError("That test has no questions yet.")

        session = QuizSession(
            id=uuid.uuid4().hex,
            deck_id=paper_id,
            deck_title=title,
            mode=TEST_MODE,
            owner_id=owner_id,
            questions=questions,
            assignment_id=assignment_id,
            part_id=part_id,
            sections=sections,
            test_id=test_id,
        )
        self._store.add(session)
        return session

    def get_session(self, session_id: str) -> QuizSession:
        session = self._store.get(session_id)
        if session is None:
            raise QuizError("Quiz session was not found or has expired.")
        return session

    async def answer(
        self,
        session_id: str,
        question_id: str,
        *,
        option_id: str | None = None,
        text: str | None = None,
    ) -> tuple[GeneratedQuestion, int, int | None]:
        """Grade one answer.

        Returns the graded question, the bamboo awarded for it and the learner's
        new balance (``None`` for guests, who have no wallet).
        """
        session = self.get_session(session_id)
        # A test is handed in as a whole paper. Refused here and not only in the
        # UI: this endpoint answers with `correct_option_id`, so leaving it open
        # on a test session would let anyone read the key one question at a
        # time and make the "nothing until you submit" rule decorative.
        if session.mode == TEST_MODE:
            raise QuizError("Hand this test in as a whole paper.")
        question = session.question(question_id)
        if question is None:
            raise QuizError("Question does not belong to this quiz session.")
        if question.is_answered:
            raise QuizError("This question has already been answered.")

        if question.answer_type == "choice":
            self._grade_choice(question, option_id)
        else:
            self._grade_text(question, text)
        question.answered = True

        # Paid as practice on the device pays: right answers in a row
        # multiply, mistakes cost (`practice_payout`). By how well it was
        # answered, not what the question was worth.
        awarded, balance = await self._reward_practice(session, question.credit)
        return question, awarded, balance

    async def submit_all(
        self, session_id: str, answers: list[tuple[str, str | None, str | None]]
    ) -> tuple[QuizSession, int, int | None]:
        """Grade a whole paper at once, the way a test is sat.

        Practice grades one answer at a time because immediate feedback is the
        point. A test must not work that way: showing whether an answer was
        right before the paper is handed in tells the student what to change,
        and letting them change it would hand out bamboo per toggle. So the
        answers are collected on the client, sent together, and graded once.

        Refuses a session that is already finished, which is what stops a paper
        being submitted twice.
        """
        session = self.get_session(session_id)
        if session.mode != TEST_MODE:
            raise QuizError("Only a test is handed in as a whole paper.")
        if session.is_finished:
            raise QuizError("This test has already been submitted.")

        provided = {question_id: (option_id, text) for question_id, option_id, text in answers}
        unknown = provided.keys() - {question.id for question in session.questions}
        if unknown:
            raise QuizError("An answer does not belong to this test.")

        for question in session.questions:
            option_id, text = provided.get(question.id, (None, None))
            if question.answer_type == "choice":
                # An unanswered question scores zero rather than blocking the
                # submission: running out of time is a legitimate way to finish.
                if option_id:
                    self._grade_choice(question, option_id)
                else:
                    question.credit = 0.0
            else:
                if (text or "").strip():
                    self._grade_text(question, text)
                else:
                    question.credit = 0.0
            question.answered = True

        # One payout for the paper, from its total credit.
        awarded, balance = await self._reward(session, sum(q.credit for q in session.questions))
        return session, awarded, balance

    # -- grading ---------------------------------------------------------
    @staticmethod
    def _grade_choice(question: GeneratedQuestion, option_id: str | None) -> None:
        if not option_id:
            raise QuizError("This question needs one of the options to be selected.")
        if all(option.id != option_id for option in question.options):
            raise QuizError("Selected option does not belong to this question.")
        question.answered_option_id = option_id
        question.credit = FULL_CREDIT if option_id == question.correct_option_id else 0.0

    @staticmethod
    def _grade_text(question: GeneratedQuestion, text: str | None) -> None:
        if not normalise_reading(text or ""):
            raise QuizError("Type the reading before submitting.")

        # With only a model answer (every generated exercise) this is the
        # reading exercise's grading; a teacher's question may accept more.
        grade = grade_typed(
            text or "",
            question.expected_text or "",
            kana=question.kana_answer,
            accepted=question.accepted_answers,
        )
        question.answered_text = grade.answer
        question.diff = grade.diff
        question.credit = grade.credit
        question.shown_answer = grade.compared_with

    # -- rewards ---------------------------------------------------------
    async def _reward_practice(self, session: QuizSession, credit: float) -> tuple[int, int | None]:
        if self._rewards is None or session.owner_id is None:
            return 0, None
        awarded = step(session.payout, credit, self._rewards.payout_rules()).amount
        # The wallet moves by what the session pays so far, which stops at
        # zero: a mistake takes back what this session paid, never more.
        before = max(0, session.payout_total)
        session.payout_total += awarded
        paid = max(0, session.payout_total) - before
        balance = await self._rewards.apply_bamboo(session.owner_id, paid)
        session.bamboo_awarded += paid
        if session.is_finished and not session.practice_recorded:
            session.practice_recorded = True
            await self._rewards.record_practice(session.owner_id)
        return awarded, balance

    async def _reward(self, session: QuizSession, score: float) -> tuple[int, int | None]:
        """A test's payout: flat, from the paper's total credit."""
        if self._rewards is None or session.owner_id is None:
            return 0, None
        awarded = await self._rewards.award_bamboo(session.owner_id, score)
        session.bamboo_awarded += awarded

        # Turning up counts even when the score was poor, so the garden rewards
        # the habit rather than the result. Guarded because this runs on every
        # answer, and only the one that completes the session should fire it.
        if session.is_finished and not session.practice_recorded:
            session.practice_recorded = True
            await self._rewards.record_practice(session.owner_id)

        return awarded, await self._rewards.balance(session.owner_id)
