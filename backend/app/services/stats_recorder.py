"""Writing down every graded answer, for the statistics.

Called wherever the server grades: a practice session synced from a device
(``SyncService``) and a session graded on the server — a test handed in, or
online practice (``api/v1/quiz.py``). Each answer becomes one ``AnswerEvent``
with what was asked, what was given, the credit, and what kind of mistake it
was (``app.services.mistakes``), and the schedule of what was asked follows
(``app.services.schedule_service``).

Nothing is graded here: the credit and the form an answer was compared with
come from the grader, so the statistics can never disagree with the score.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.exercises.base import Exercise, Grade, GradeScope
from app.exercises.items import Item, ref_of
from app.exercises.registry import get_exercise
from app.repositories.schedule_repository import ScheduleRepository
from app.services.mistakes import Classified, classify_choice, classify_typed, kanji_of
from app.services.schedule_service import ScheduleService

if TYPE_CHECKING:
    from app.exercises.base import GeneratedQuestion
    from app.models.sync import PracticeAnswer
    from app.models.quiz import QuizSession

#: The longest answer kept; the sync accepts no longer one anyway.
MAX_GIVEN = 200


@dataclass
class GradedAnswer:
    """One answer of a synced session, as the sync graded it."""

    answer: "PracticeAnswer"
    item: Item
    grade: Grade
    exercise: Exercise
    #: What it was graded against.
    scope: GradeScope
    #: ``False``: too weak to tell what is known (``app.exercises.evidence``).
    moves_schedule: bool = True


class StatsRecorder:
    def __init__(self, session: AsyncSession, schedules: ScheduleService | None = None) -> None:
        self._session = session
        self._schedules = schedules or ScheduleService(ScheduleRepository(session))

    # -- practice synced from a device ---------------------------------------
    async def practice(
        self,
        *,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        graded: list[GradedAnswer],
        answered_at: datetime,
        assignment_id: uuid.UUID | None,
        app: str | None = None,
    ) -> None:
        """``app``: the game it was played in (``source = "game"``)."""
        for entry in graded:
            item = entry.item
            given, classified = entry.exercise.classify(item, entry.answer, entry.grade, entry.scope)
            self._add(
                user_id=user_id,
                answered_at=answered_at,
                source="homework" if assignment_id else "game" if app else "practice",
                app=app,
                moves_schedule=entry.moves_schedule,
                attempt_id=attempt_id,
                deck_id=entry.scope.deck.db_id,
                assignment_id=assignment_id,
                mode=entry.exercise.key,
                item=item,
                language=entry.scope.context.language,
                credit=entry.grade.credit,
                given=given,
                classified=classified,
            )
        await self._session.flush()
        await self._schedules.answered(
            user_id,
            ((str(ref_of(entry.item)), entry.exercise.skill) for entry in graded if entry.moves_schedule),
        )

    # -- sessions graded on the server -----------------------------------------
    async def session(
        self,
        *,
        user_id: uuid.UUID,
        session: "QuizSession",
        answered_at: datetime,
        deck_db_id: uuid.UUID | None = None,
    ) -> None:
        """Every answered question of a server-side session.

        A test's questions were written by hand, so there is no word behind
        them: the prompt stands in for one, and the kanji are those of the
        prompt and of the right answer.
        """
        from app.services.quiz_service import TEST_MODE

        attempt_id = uuid.uuid4()
        assignment_id = _uuid(session.assignment_id)
        is_test = session.mode == TEST_MODE
        test_id = _uuid(session.deck_id) if is_test else None

        for question in session.questions:
            if not question.answered:
                continue
            prompt = question.prompt
            right = next(
                (o.text for o in question.options if o.id == question.correct_option_id), ""
            )
            given, classified = classify_question(question, mode=session.mode, is_test=is_test)
            self._add(
                user_id=user_id,
                answered_at=answered_at,
                source="homework" if assignment_id else ("test" if is_test else "practice"),
                attempt_id=attempt_id,
                deck_id=deck_db_id,
                assignment_id=assignment_id,
                test_id=test_id,
                question_id=_uuid(question.id) if is_test else None,
                mode=session.mode,
                item=prompt,
                language=session.language,
                credit=question.credit,
                given=given,
                classified=classified,
                is_test=is_test,
                answer=(question.expected_text or right) if is_test else None,
                extra_kanji=f"{question.expected_text or ''}{right}" if is_test else "",
            )
        await self._session.flush()
        exercise = get_exercise(session.mode)
        if exercise and not is_test:
            await self._schedules.answered(
                user_id, ((str(ref_of(q.prompt)), exercise.skill) for q in session.questions if q.answered)
            )

    # -- the row -------------------------------------------------------------
    def _add(
        self,
        *,
        user_id: uuid.UUID,
        answered_at: datetime,
        source: str,
        attempt_id: uuid.UUID,
        deck_id: uuid.UUID | None,
        assignment_id: uuid.UUID | None,
        mode: str,
        item: Item,
        language: str | None,
        credit: float,
        given: str,
        classified: Classified,
        test_id: uuid.UUID | None = None,
        question_id: uuid.UUID | None = None,
        is_test: bool = False,
        answer: str | None = None,
        extra_kanji: str = "",
        app: str | None = None,
        moves_schedule: bool = True,
    ) -> None:
        exercise = get_exercise(mode)
        self._session.add(
            models.AnswerEvent(
                user_id=user_id,
                answered_at=answered_at,
                source=source,
                app=app,
                moves_schedule=moves_schedule,
                attempt_id=attempt_id,
                deck_id=deck_id,
                assignment_id=assignment_id,
                test_id=test_id,
                question_id=question_id,
                mode=mode,
                vocab_id=None if is_test else _uuid(item.id),
                kb_entity_id=None if is_test else item.kb_entity_id,
                item=None if is_test else str(ref_of(item)),
                skill=exercise.skill if exercise else None,
                self_graded=bool(exercise and exercise.self_graded),
                word=item.surface,
                # A test: the model answer, and the note under the prompt.
                reading=(answer or "") if is_test else item.reading,
                meaning=item.imi if is_test else item.meaning_in(language),
                kanji=kanji_of(item.surface, extra_kanji),
                blamed=classified.blamed,
                credit=max(0.0, min(1.0, float(credit))),
                given=given[:MAX_GIVEN],
                mistakes=classified.mistakes,
                confused_with=classified.confused_with,
            )
        )


def classify_question(
    question: "GeneratedQuestion", *, mode: str, is_test: bool
) -> tuple[str, Classified]:
    """What was given for one answered question of a server-side session, and
    what kind of mistake it was.

    Shared by the statistics and by the paper a student reads back
    (``app.services.test_review``), so the two never disagree.
    """
    prompt = question.prompt
    exercise = get_exercise(mode)
    right = next((o.text for o in question.options if o.id == question.correct_option_id), "")
    if question.answer_type == "choice":
        given = next((o.text for o in question.options if o.id == question.answered_option_id), "")
        if is_test:
            # The options are just text, so there is no word to name.
            classified = (
                Classified()
                if question.credit >= 1
                else Classified(["other_choice"], kanji_of(prompt.surface, right))
            )
        else:
            classified = classify_choice(
                question.credit,
                word=prompt.surface,
                reading=prompt.reading,
                picked_word=given if exercise and exercise.expected_field == "word" else None,
            )
        return given, classified
    given = question.answered_text or ""
    compared = question.shown_answer or question.expected_text or ""
    classified = classify_typed(
        given,
        compared,
        question.credit,
        word=prompt.surface,
        segments=None if is_test else prompt.segments,
        extra_kanji=f"{question.expected_text or ''}{right}" if is_test else "",
    )
    return given, classified


def _uuid(value: str | None) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None
