"""Quiz session lifecycle: create -> answer question by question -> summary.

Sessions live in memory, which matches the "JSON files as a mock database"
stage of the project. Replacing ``InMemorySessionStore`` with a persistent store
is the only change needed to survive restarts.
"""

from __future__ import annotations

import random
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.core.config import Settings
from app.repositories.json_deck_repository import JsonDeckRepository
from app.services.generators import (
    DEFAULT_MODE,
    GeneratedQuestion,
    GeneratorContext,
    get_generator,
)


class QuizError(Exception):
    """Raised when a quiz cannot be created or answered."""


@dataclass
class QuizSession:
    id: str
    deck_id: str
    deck_title: str
    mode: str
    owner_id: str | None
    questions: list[GeneratedQuestion]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def answered_count(self) -> int:
        return sum(1 for question in self.questions if question.is_answered)

    @property
    def correct_count(self) -> int:
        return sum(1 for question in self.questions if question.is_answered and question.is_correct)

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


class QuizService:
    def __init__(
        self,
        decks: JsonDeckRepository,
        settings: Settings,
        store: InMemorySessionStore | None = None,
    ) -> None:
        self._decks = decks
        self._settings = settings
        self._store = store or InMemorySessionStore()

    def create_session(
        self,
        deck_id: str,
        *,
        mode: str = DEFAULT_MODE,
        question_count: int | None = None,
        choice_count: int | None = None,
        owner_id: str | None = None,
        seed: int | None = None,
    ) -> QuizSession:
        deck = self._decks.get_deck(deck_id)
        if deck is None:
            raise QuizError(f"Deck '{deck_id}' was not found.")

        generator = get_generator(mode)
        if generator is None:
            raise QuizError(f"Unknown quiz mode '{mode}'.")

        context = GeneratorContext(
            question_count=min(
                question_count or self._settings.default_question_count,
                self._settings.max_question_count,
            ),
            choice_count=choice_count or self._settings.default_choice_count,
            rng=random.Random(seed),
        )
        questions = generator.generate(deck, context)
        if not questions:
            raise QuizError(f"Deck '{deck_id}' does not contain enough data for this quiz.")

        session = QuizSession(
            id=uuid.uuid4().hex,
            deck_id=deck.id,
            deck_title=deck.title,
            mode=mode,
            owner_id=owner_id,
            questions=questions,
        )
        self._store.add(session)
        return session

    def get_session(self, session_id: str) -> QuizSession:
        session = self._store.get(session_id)
        if session is None:
            raise QuizError("Quiz session was not found or has expired.")
        return session

    def answer(self, session_id: str, question_id: str, option_id: str) -> GeneratedQuestion:
        session = self.get_session(session_id)
        question = session.question(question_id)
        if question is None:
            raise QuizError("Question does not belong to this quiz session.")
        if question.is_answered:
            raise QuizError("This question has already been answered.")
        if all(option.id != option_id for option in question.options):
            raise QuizError("Selected option does not belong to this question.")

        question.answered_option_id = option_id
        return question
