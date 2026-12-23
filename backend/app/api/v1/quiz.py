from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status

from app.api.deps import (
    AssessmentServiceDep,
    OptionalUserDep,
    QuizServiceDep,
    SessionDep,
    StatsRecorderDep,
)
from app.models.quiz import QuizSession
from app.models.user import User
from app.schemas.quiz import (
    AnswerRequest,
    AnswerWord,
    AnswerResponse,
    CreateSessionRequest,
    DiffCellPublic,
    QuestionResult,
    QuizModeInfo,
    QuizModesResponse,
    QuizSessionPublic,
    SessionProgress,
    SubmitTestRequest,
    TestResultResponse,
    WordReadingPublic,
)
from app.services.assessment_service import AssessmentError
from app.exercises.registry import available_exercises
from app.services.quiz_service import QuizError
from app.services.test_review import review_of, stored

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/quiz", tags=["quiz"])


async def _own_session(
    quiz: QuizServiceDep, session_id: str, user: User | None, *, to_answer: bool = False
) -> QuizSession:
    """A session, for the one who started it: anybody else could read the
    answers without it counting as an attempt. A guest's is anybody's."""
    session = await quiz.get_session(session_id, to_answer=to_answer)
    if session.owner_id is not None and (user is None or user.id != session.owner_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That quiz session was not found.")
    return session


@router.get("/modes", response_model=QuizModesResponse)
async def list_modes() -> QuizModesResponse:
    return QuizModesResponse(
        modes=[
            QuizModeInfo(
                key=exercise.key,
                label=exercise.label,
                description=exercise.description,
                answer_type=exercise.answer_type,
                skill=exercise.skill,
                options=list(exercise.options),
            )
            for exercise in available_exercises()
            if not exercise.self_graded
        ]
    )


@router.post("/sessions", response_model=QuizSessionPublic, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: CreateSessionRequest, quiz: QuizServiceDep, db: SessionDep, user: OptionalUserDep
) -> QuizSessionPublic:
    try:
        session = await quiz.create_session(
            payload.deck_id,
            mode=payload.mode,
            question_count=payload.question_count,
            choice_count=payload.choice_count,
            owner_id=user.id if user else None,
        )
    except QuizError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await db.commit()
    return QuizSessionPublic.from_session(session)


@router.get("/sessions/{session_id}", response_model=QuizSessionPublic)
async def get_session(session_id: str, quiz: QuizServiceDep, user: OptionalUserDep) -> QuizSessionPublic:
    try:
        session = await _own_session(quiz, session_id, user)
    except QuizError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return QuizSessionPublic.from_session(session)


@router.post("/sessions/{session_id}/answers", response_model=AnswerResponse)
async def answer_question(
    session_id: str,
    payload: AnswerRequest,
    quiz: QuizServiceDep,
    assessments: AssessmentServiceDep,
    stats: StatsRecorderDep,
    db: SessionDep,
    user: OptionalUserDep,
) -> AnswerResponse:
    try:
        session = await _own_session(quiz, session_id, user, to_answer=True)
        question, awarded, balance = await quiz.answer(
            session,
            payload.question_id,
            option_id=payload.option_id,
            text=payload.text,
        )
    except QuizError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    # Finishing an attempt at homework files the result for the teacher.
    submission = None
    if session.assignment_id and session.is_finished and user is not None:
        try:
            assignment, part = await assessments.assignment_for_attempt(
                session.assignment_id, user, session.part_id
            )
            submission = await assessments.record_attempt(
                assignment, part, user, score=session.score, max_score=session.max_score
            )
        except AssessmentError as exc:
            # The quiz itself still stands; only the filing failed.
            logger.warning("Could not record attempt at %s: %s", session.assignment_id, exc)

    # A test sat straight from the Tests tab is filed against the test instead.
    # The two are mutually exclusive: a session carries one id or the other.
    if session.test_id and session.is_finished and user is not None:
        try:
            await assessments.record_test_attempt(
                session.test_id, user, score=session.score, max_score=session.max_score
            )
        except AssessmentError as exc:
            logger.warning("Could not record test attempt at %s: %s", session.test_id, exc)

    # The whole session for the statistics, once, on its last answer.
    if session.is_finished and user is not None:
        await stats.session(
            user_id=uuid.UUID(user.id), session=session, answered_at=datetime.now(timezone.utc)
        )

    await db.commit()

    return AnswerResponse(
        submission=submission,
        question_id=question.id,
        answer_type=question.answer_type,
        score=question.score,
        points=question.points,
        is_correct=question.is_correct,
        selected_option_id=question.answered_option_id,
        correct_option_id=question.correct_option_id,
        submitted_text=question.answered_text,
        expected_text=question.shown_answer or question.expected_text,
        diff=[DiffCellPublic.from_cell(cell) for cell in question.diff],
        answer_word=AnswerWord.of(question),
        readings=WordReadingPublic.all_of(question),
        progress=SessionProgress.from_session(session),
        bamboo_awarded=awarded,
        bamboo_balance=balance,
    )


@router.post("/sessions/{session_id}/submit", response_model=TestResultResponse)
async def submit_test(
    session_id: str,
    payload: SubmitTestRequest,
    quiz: QuizServiceDep,
    assessments: AssessmentServiceDep,
    stats: StatsRecorderDep,
    db: SessionDep,
    user: OptionalUserDep,
) -> TestResultResponse:
    """Hand in a whole paper.

    Separate from `/answers` because a test is graded in one go: nothing is
    revealed, and nothing is paid out, until the paper is in. Submitting twice
    is refused by the service, so a reloaded page cannot double-score.
    """
    # A test's limit on attempts, and no handing in once the answers are out.
    release = None
    try:
        session = await _own_session(quiz, session_id, user, to_answer=True)
    except QuizError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if user is not None:
        try:
            release = await assessments.hand_in_release(
                student=user,
                test_id=session.test_id,
                assignment_id=session.assignment_id,
                part_id=session.part_id,
            )
        except AssessmentError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    try:
        awarded, balance = await quiz.submit_all(
            session,
            [(item.question_id, item.option_id, item.text) for item in payload.answers],
        )
    except QuizError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    # The paper as it was sat, kept with the attempt so it can be read back.
    review = review_of(session)
    kept = stored(review)

    submission = None
    if session.assignment_id and user is not None:
        try:
            assignment, part = await assessments.assignment_for_attempt(
                session.assignment_id, user, session.part_id
            )
            submission = await assessments.record_attempt(
                assignment, part, user, score=session.score, max_score=session.max_score, review=kept
            )
        except AssessmentError as exc:
            logger.warning("Could not record attempt at %s: %s", session.assignment_id, exc)

    if session.test_id and user is not None:
        try:
            await assessments.record_test_attempt(
                session.test_id, user, score=session.score, max_score=session.max_score, review=kept
            )
        except AssessmentError as exc:
            logger.warning("Could not record test attempt at %s: %s", session.test_id, exc)

    # Every question, for the teacher's question analysis and the statistics.
    if user is not None:
        await stats.session(
            user_id=uuid.UUID(user.id), session=session, answered_at=datetime.now(timezone.utc)
        )

    await db.commit()

    # The marks question by question give the key away: they wait, with the
    # paper, until the test's rule lets this student read it. The score does not.
    now = datetime.now(timezone.utc)
    released = release.after(release.attempts_used + 1) if release is not None else None
    shown = released is None or released.shown(now)
    return TestResultResponse(
        results=(
            [QuestionResult.from_question(question) for question in session.questions]
            if shown
            else []
        ),
        progress=SessionProgress.from_session(session),
        bamboo_awarded=awarded,
        bamboo_balance=balance,
        submission=submission,
        review=review if shown else [],
        release=released.public(now) if released is not None else None,
    )
