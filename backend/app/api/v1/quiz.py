from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import OptionalUserDep, QuizServiceDep
from app.schemas.quiz import (
    AnswerRequest,
    AnswerResponse,
    CreateSessionRequest,
    QuizModeInfo,
    QuizModesResponse,
    QuizSessionPublic,
    SessionProgress,
)
from app.services.generators import available_generators
from app.services.quiz_service import QuizError, QuizSession

router = APIRouter(prefix="/quiz", tags=["quiz"])


def _progress(session: QuizSession) -> SessionProgress:
    return SessionProgress(
        answered=session.answered_count,
        correct=session.correct_count,
        total=len(session.questions),
        finished=session.is_finished,
    )


@router.get("/modes", response_model=QuizModesResponse)
def list_modes() -> QuizModesResponse:
    return QuizModesResponse(
        modes=[
            QuizModeInfo(key=g.key, label=g.label, description=g.description)
            for g in available_generators()
        ]
    )


@router.post("/sessions", response_model=QuizSessionPublic, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: CreateSessionRequest, quiz: QuizServiceDep, user: OptionalUserDep
) -> QuizSessionPublic:
    try:
        session = quiz.create_session(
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
def get_session(session_id: str, quiz: QuizServiceDep) -> QuizSessionPublic:
    try:
        session = quiz.get_session(session_id)
    except QuizError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return QuizSessionPublic.from_session(session)


@router.post("/sessions/{session_id}/answers", response_model=AnswerResponse)
def answer_question(
    session_id: str, payload: AnswerRequest, quiz: QuizServiceDep
) -> AnswerResponse:
    try:
        question = quiz.answer(session_id, payload.question_id, payload.option_id)
        session = quiz.get_session(session_id)
    except QuizError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return AnswerResponse(
        question_id=question.id,
        selected_option_id=payload.option_id,
        correct_option_id=question.correct_option_id,
        is_correct=question.is_correct,
        progress=_progress(session),
    )
