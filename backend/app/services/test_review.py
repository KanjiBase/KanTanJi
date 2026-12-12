"""The paper a student reads back after handing in a test.

Built from the marked session when the paper is handed in
(``api/v1/quiz.py``, ``submit_test``), sent back with the marks, and kept with
the attempt (``TestSubmission.review``, ``AssignmentSubmission.review``) so the
results page can show it again later.

It is a copy of the paper as it was sat, not a link to the test: editing a test
rewrites all of its questions (``AssessmentRepository.replace_questions``), and
that must neither lose a student's answers nor change them after the fact.

Each question carries the same mistake kinds the statistics count
(``stats_recorder.classify_question``), worked out once from the same grade.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.models.classroom import (
    AnswerType,
    AttemptReview,
    ReviewDiffCell,
    ReviewOption,
    ReviewQuestion,
)
from app.services.stats_recorder import classify_question

if TYPE_CHECKING:
    from app.db import models
    from app.services.quiz_service import QuizSession


def review_of(session: "QuizSession") -> list[ReviewQuestion]:
    """Every question of a handed-in paper, in the order it was sat."""
    questions: list[ReviewQuestion] = []
    for position, question in enumerate(session.questions):
        _, classified = classify_question(question, mode=session.mode, is_test=True)
        typed = question.answer_type == "text"
        compared = (question.shown_answer or question.expected_text) if typed else None
        questions.append(
            ReviewQuestion(
                position=position,
                answer_type=AnswerType(question.answer_type),
                prompt=question.prompt.surface,
                prompt_note=question.prompt.imi,
                points=question.points,
                score=question.score,
                is_correct=question.is_correct,
                options=[
                    ReviewOption(
                        id=option.id,
                        text=option.text,
                        is_correct=option.id == question.correct_option_id,
                        note=option.note,
                    )
                    for option in question.options
                ],
                picked_option_id=question.answered_option_id,
                typed=(question.answered_text or "") if typed else None,
                expected_text=compared,
                # Only worth a line of its own when the answer was compared with
                # another accepted form (the kana one, or a synonym).
                model_answer=(
                    question.expected_text
                    if typed and question.expected_text and question.expected_text != compared
                    else None
                ),
                diff=[
                    ReviewDiffCell(status=cell.status, expected=cell.expected, actual=cell.actual)
                    for cell in question.diff
                ],
                mistakes=list(classified.mistakes),
            )
        )
    return questions


def stored(review: list[ReviewQuestion]) -> list[dict]:
    """The paper as it is kept in a submission's ``review`` column."""
    return [question.model_dump(mode="json") for question in review]


def attempt_of(
    row: "models.TestSubmission | models.AssignmentSubmission",
) -> AttemptReview:
    """One kept attempt, read back."""
    return AttemptReview(
        id=str(row.id),
        submitted_at=row.submitted_at,
        score=row.score,
        max_score=row.max_score,
        questions=[ReviewQuestion.model_validate(item) for item in row.review or []],
    )
