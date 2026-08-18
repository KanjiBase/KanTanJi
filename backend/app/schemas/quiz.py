"""Wire format for the quiz endpoints.

The correct answer is never part of a question payload -- it is only revealed in
the response to an answer submission.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.deck import RubySegment
from app.services.generators import DEFAULT_MODE, GeneratedQuestion
from app.services.quiz_service import QuizSession


class QuizModeInfo(BaseModel):
    key: str
    label: str
    description: str


class QuizModesResponse(BaseModel):
    modes: list[QuizModeInfo]
    default_mode: str = DEFAULT_MODE


class CreateSessionRequest(BaseModel):
    deck_id: str
    mode: str = DEFAULT_MODE
    question_count: int | None = Field(default=None, ge=1, le=50)
    choice_count: int | None = Field(default=None, ge=2, le=8)


class QuestionPrompt(BaseModel):
    """What the learner is shown: the word, with furigana kept separate."""

    vocab_id: str
    kanji: str
    surface: str
    reading: str
    segments: list[RubySegment]


class OptionPublic(BaseModel):
    id: str
    text: str


class QuestionPublic(BaseModel):
    id: str
    index: int
    prompt: QuestionPrompt
    options: list[OptionPublic]

    @classmethod
    def from_question(cls, question: GeneratedQuestion, index: int) -> "QuestionPublic":
        item = question.prompt
        return cls(
            id=question.id,
            index=index,
            prompt=QuestionPrompt(
                vocab_id=item.id,
                kanji=item.kanji,
                surface=item.surface,
                reading=item.reading,
                segments=item.segments,
            ),
            options=[OptionPublic(id=o.id, text=o.text) for o in question.options],
        )


class SessionProgress(BaseModel):
    answered: int
    correct: int
    total: int
    finished: bool


class QuizSessionPublic(BaseModel):
    id: str
    deck_id: str
    deck_title: str
    mode: str
    questions: list[QuestionPublic]
    progress: SessionProgress

    @classmethod
    def from_session(cls, session: QuizSession) -> "QuizSessionPublic":
        return cls(
            id=session.id,
            deck_id=session.deck_id,
            deck_title=session.deck_title,
            mode=session.mode,
            questions=[
                QuestionPublic.from_question(q, index) for index, q in enumerate(session.questions)
            ],
            progress=SessionProgress(
                answered=session.answered_count,
                correct=session.correct_count,
                total=len(session.questions),
                finished=session.is_finished,
            ),
        )


class AnswerRequest(BaseModel):
    question_id: str
    option_id: str


class AnswerResponse(BaseModel):
    question_id: str
    selected_option_id: str
    correct_option_id: str
    is_correct: bool
    progress: SessionProgress
