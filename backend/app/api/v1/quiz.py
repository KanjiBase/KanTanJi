from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import OptionalUserDep, QuizServiceDep, SessionDep
from app.schemas.quiz import (
    AnswerRequest,
    AnswerResponse,
    CreateSessionRequest,
    DiffCellPublic,
    QuizModeInfo,
    QuizModesResponse,
    QuizSessionPublic,
    SessionProgress,
)
from app.services.generators import available_generators
from app.services.quiz_service import QuizError

router = APIRouter(prefix="/quiz", tags=["quiz"])


@router.get("/modes", response_model=QuizModesResponse)
async def list_modes() -> QuizModesResponse:
    return QuizModesResponse(
        modes=[
            QuizModeInfo(
                key=g.key, label=g.label, description=g.description, answer_type=g.answer_type
            )
            for g in available_generators()
        ]
    )


@router.post("/sessions", response_model=QuizSessionPublic, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: CreateSessionRequest, quiz: QuizServiceDep, user: OptionalUserDep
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
    return QuizSessionPublic.from_session(session)


@router.get("/sessions/{session_id}", response_model=QuizSessionPublic)
async def get_session(session_id: str, quiz: QuizServiceDep) -> QuizSessionPublic:
    try:
        session = quiz.get_session(session_id)
    except QuizError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return QuizSessionPublic.from_session(session)


@router.post("/sessions/{session_id}/answers", response_model=AnswerResponse)
async def answer_question(
    session_id: str, payload: AnswerRequest, quiz: QuizServiceDep, db: SessionDep
) -> AnswerResponse:
    try:
        question, awarded, balance = await quiz.answer(
            session_id,
            payload.question_id,
            option_id=payload.option_id,
            text=payload.text,
        )
        session = quiz.get_session(session_id)
    except QuizError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    # The bamboo award is the only thing that touches the database here.
    await db.commit()

    return AnswerResponse(
        question_id=question.id,
        answer_type=question.answer_type,
        score=question.score,
        is_correct=question.is_correct,
        selected_option_id=question.answered_option_id,
        correct_option_id=question.correct_option_id,
        submitted_text=question.answered_text,
        expected_text=question.expected_text,
        diff=[DiffCellPublic.from_cell(cell) for cell in question.diff],
        progress=SessionProgress.from_session(session),
        bamboo_awarded=awarded,
        bamboo_balance=balance,
    )
