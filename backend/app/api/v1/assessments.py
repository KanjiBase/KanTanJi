"""Teacher-written tests and homework, and students sitting them."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import (
    AssessmentServiceDep,
    CurrentUserDep,
    QuizServiceDep,
    SessionDep,
    TeacherDep,
)
from app.models.classroom import (
    Assignment,
    AssignmentKind,
    AttemptRecord,
    MyResults,
    Test,
    TestForStudent,
    TestForTeacher,
)
from app.schemas.classroom import (
    AnswerPreviewRequest,
    AnswerPreviewResponse,
    AssignmentListResponse,
    CreateAssignmentRequest,
    CreateTestRequest,
    DrawnQuestions,
    DrawRequest,
    PartInput,
    UpdateAssignmentRequest,
    UpdateTestRequest,
)
from app.schemas.quiz import QuizSessionPublic
from app.services.assessment_service import AssessmentError
from app.services.quiz_service import QuizError
from app.steps.exercise import ExerciseSettings

router = APIRouter(tags=["teaching"])


def _failed(exc: Exception) -> HTTPException:
    message = str(exc)
    code = (
        status.HTTP_404_NOT_FOUND
        if "was not found" in message
        else status.HTTP_400_BAD_REQUEST
    )
    return HTTPException(status_code=code, detail=message)


# ==========================================================================
# Tests
# ==========================================================================
@router.get("/tests", response_model=list[TestForTeacher])
async def list_tests(
    assessments: AssessmentServiceDep, teacher: TeacherDep
) -> list[TestForTeacher]:
    """Your tests, each with how your classes are doing on it."""
    return await assessments.list_tests(teacher)


@router.post("/tests", response_model=Test, status_code=status.HTTP_201_CREATED)
async def create_test(
    payload: CreateTestRequest,
    assessments: AssessmentServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Test:
    try:
        test = await assessments.create_test(
            teacher,
            title=payload.title,
            description=payload.description,
            classroom_ids=payload.classroom_ids,
            available_from=payload.available_from,
            due_at=payload.due_at,
            max_attempts=payload.max_attempts,
            results_shown=payload.results_shown,
            unit_id=payload.unit_id,
            parts=payload.parts or [PartInput(kind="questions", questions=payload.questions)],
        )
    except AssessmentError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return test


@router.post("/tests/answer-preview", response_model=AnswerPreviewResponse)
async def preview_answer(
    payload: AnswerPreviewRequest, assessments: AssessmentServiceDep, teacher: TeacherDep
) -> AnswerPreviewResponse:
    """For the test editor: the kana form a typed question would accept, any
    pattern that cannot be used, and how a sample answer would score.

    Graded by the same code as a handed-in paper, so there is no second,
    JavaScript, regular-expression engine to disagree with it.
    """
    return await assessments.preview_answer(
        expected_text=payload.expected_text,
        accept_kana=payload.accept_kana,
        kana_answer=payload.kana_answer,
        accepted_answers=[row.model_dump() for row in payload.accepted_answers],
        sample=payload.sample,
    )


@router.post("/tests/draw", response_model=DrawnQuestions)
async def draw_questions(
    payload: DrawRequest, assessments: AssessmentServiceDep, teacher: TeacherDep
) -> DrawnQuestions:
    """For the editor of tests and homework: questions an exercise would ask of
    a deck. Nothing is saved; the teacher keeps, changes or draws them again."""
    try:
        questions = await assessments.draw_questions(teacher, payload.deck_id, payload.settings)
    except AssessmentError as exc:
        raise _failed(exc) from exc
    return DrawnQuestions(questions=questions)


@router.get("/tests/available", response_model=list[TestForStudent])
async def list_available_tests(
    assessments: AssessmentServiceDep, user: CurrentUserDep
) -> list[TestForStudent]:
    """Tests set for a class this user is in, answer keys stripped.

    Declared before `/tests/{test_id}` so the literal path is not swallowed by
    the parameter.
    """
    return await assessments.list_tests_for_student(user)


@router.post(
    "/tests/{test_id}/attempts",
    response_model=QuizSessionPublic,
    status_code=status.HTTP_201_CREATED,
)
async def start_test_attempt(
    test_id: str,
    assessments: AssessmentServiceDep,
    quiz: QuizServiceDep,
    db: SessionDep,
    user: CurrentUserDep,
) -> QuizSessionPublic:
    """Sit a test directly, outside any homework."""
    try:
        test = await assessments.test_for_attempt(test_id, user)
        session = await quiz.create_paper_session(
            test.title, test.parts, paper_id=str(test.id), owner_id=user.id, test_id=str(test.id)
        )
    except (AssessmentError, QuizError) as exc:
        raise _failed(exc) from exc
    await db.commit()
    return QuizSessionPublic.from_session(session)


@router.get("/tests/{test_id}/attempts", response_model=list[AttemptRecord])
async def list_test_attempts(
    test_id: str, student_id: str, assessments: AssessmentServiceDep, teacher: TeacherDep
) -> list[AttemptRecord]:
    """Every time one student sat this test, newest first. For its author."""
    try:
        return await assessments.test_attempts(test_id, teacher, student_id)
    except AssessmentError as exc:
        raise _failed(exc) from exc


@router.get("/tests/{test_id}/my-results", response_model=MyResults)
async def my_test_results(
    test_id: str, assessments: AssessmentServiceDep, user: CurrentUserDep
) -> MyResults:
    """Your own attempts at a test sat directly, newest first, each with the
    paper as you sat it: the questions, your answers, the right ones, the
    teacher's notes on wrong options and the kinds of mistake."""
    try:
        return await assessments.my_test_results(test_id, user)
    except AssessmentError as exc:
        raise _failed(exc) from exc


@router.get("/tests/{test_id}", response_model=Test)
async def get_test(
    test_id: str, assessments: AssessmentServiceDep, user: CurrentUserDep
) -> Test:
    """The teacher sees the answer key; a student in the class does not."""
    try:
        return await assessments.get_test(test_id, user)
    except AssessmentError as exc:
        raise _failed(exc) from exc


@router.patch("/tests/{test_id}", response_model=Test)
async def update_test(
    test_id: str,
    payload: UpdateTestRequest,
    assessments: AssessmentServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Test:
    try:
        test = await assessments.update_test(
            test_id,
            teacher,
            title=payload.title,
            description=payload.description,
            classroom_ids=payload.classroom_ids,
            available_from=payload.available_from,
            clear_available_from=payload.clear_available_from,
            due_at=payload.due_at,
            clear_due_at=payload.clear_due_at,
            max_attempts=payload.max_attempts,
            clear_max_attempts=payload.clear_max_attempts,
            results_shown=payload.results_shown,
            parts=payload.parts,
            questions=payload.questions,
        )
    except AssessmentError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return test


@router.delete("/tests/{test_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_test(
    test_id: str,
    assessments: AssessmentServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Response:
    try:
        await assessments.delete_test(test_id, teacher)
    except AssessmentError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ==========================================================================
# Homework
# ==========================================================================
@router.get("/assignments", response_model=AssignmentListResponse)
async def list_assignments(
    assessments: AssessmentServiceDep,
    user: CurrentUserDep,
    classroom_id: str | None = None,
) -> AssignmentListResponse:
    """Homework of classes you teach, with everybody's results, and of classes you joined, with yours."""
    return AssignmentListResponse(
        assignments=await assessments.list_assignments(user, classroom_id=classroom_id)
    )


@router.get("/assignments/{assignment_id}", response_model=Assignment)
async def get_assignment(
    assignment_id: str, assessments: AssessmentServiceDep, user: CurrentUserDep
) -> Assignment:
    try:
        return await assessments.get_assignment(assignment_id, user)
    except AssessmentError as exc:
        raise _failed(exc) from exc


@router.post("/assignments", response_model=Assignment, status_code=status.HTTP_201_CREATED)
async def create_assignment(
    payload: CreateAssignmentRequest,
    assessments: AssessmentServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Assignment:
    """Set homework for every class in `classroom_ids`."""
    return await _create_assignment(payload.classroom_ids, payload, assessments, session, teacher)


@router.post(
    "/classrooms/{classroom_id}/assignments",
    response_model=Assignment,
    status_code=status.HTTP_201_CREATED,
)
async def create_classroom_assignment(
    classroom_id: str,
    payload: CreateAssignmentRequest,
    assessments: AssessmentServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Assignment:
    """Set homework for this one class."""
    return await _create_assignment([classroom_id], payload, assessments, session, teacher)


def _only_part(payload: CreateAssignmentRequest | UpdateAssignmentRequest) -> PartInput:
    """Homework of one exercise or one test, as apps from before there were parts give it."""
    if payload.kind is AssignmentKind.test:
        return PartInput(kind="test", test_id=payload.test_id)
    if payload.kind is not AssignmentKind.deck_practice:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Say what the homework consists of.")
    chosen = payload.model_dump(
        include={"mode", "question_count", "lesson_keys", "max_level", "labels", "meaning_languages"}
    )
    return PartInput(
        kind="exercise", deck_id=payload.deck_id, settings={name: value or None for name, value in chosen.items()}
        | {"max_level": payload.max_level},
    )


async def _create_assignment(
    classroom_ids: list[str],
    payload: CreateAssignmentRequest,
    assessments: AssessmentServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Assignment:
    try:
        assignment = await assessments.create_assignment(
            classroom_ids,
            teacher,
            title=payload.title,
            instructions=payload.instructions,
            parts=payload.parts or [_only_part(payload)],
            pass_rule=payload.pass_rule,
            in_order=payload.in_order,
            due_at=payload.due_at,
            min_pass_rate=payload.min_pass_rate,
            unit_id=payload.unit_id,
        )
    except AssessmentError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return assignment


@router.patch("/assignments/{assignment_id}", response_model=Assignment)
async def update_assignment(
    assignment_id: str,
    payload: UpdateAssignmentRequest,
    assessments: AssessmentServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Assignment:
    try:
        assignment = await assessments.update_assignment(
            assignment_id,
            teacher,
            title=payload.title,
            instructions=payload.instructions,
            classroom_ids=payload.classroom_ids,
            parts=payload.parts,
            only_part=None if payload.kind is None else _only_part(payload),
            pass_rule=payload.pass_rule,
            in_order=payload.in_order,
            due_at=payload.due_at,
            clear_due_at=payload.clear_due_at,
            min_pass_rate=payload.min_pass_rate,
        )
    except AssessmentError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return assignment


@router.delete("/assignments/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_assignment(
    assignment_id: str,
    assessments: AssessmentServiceDep,
    session: SessionDep,
    teacher: TeacherDep,
) -> Response:
    try:
        await assessments.delete_assignment(assignment_id, teacher)
    except AssessmentError as exc:
        raise _failed(exc) from exc
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/assignments/{assignment_id}/my-results", response_model=MyResults)
async def my_assignment_results(
    assignment_id: str, assessments: AssessmentServiceDep, user: CurrentUserDep, part_id: str | None = None
) -> MyResults:
    """Your own attempts at a part of homework, newest first. A test or
    questions keep each paper, as `/tests/{test_id}/my-results` does.
    `part_id` may be left out where there is only one."""
    try:
        return await assessments.my_assignment_results(assignment_id, user, part_id)
    except AssessmentError as exc:
        raise _failed(exc) from exc


@router.get("/assignments/{assignment_id}/attempts", response_model=list[AttemptRecord])
async def list_attempts(
    assignment_id: str,
    student_id: str,
    assessments: AssessmentServiceDep,
    teacher: TeacherDep,
) -> list[AttemptRecord]:
    """Every attempt one student made at this homework, newest first."""
    try:
        return await assessments.assignment_attempts(assignment_id, teacher, student_id)
    except AssessmentError as exc:
        raise _failed(exc) from exc


@router.post(
    "/assignments/{assignment_id}/attempts",
    response_model=QuizSessionPublic,
    status_code=status.HTTP_201_CREATED,
)
async def start_attempt(
    assignment_id: str,
    assessments: AssessmentServiceDep,
    quiz: QuizServiceDep,
    db: SessionDep,
    user: CurrentUserDep,
    part_id: str | None = None,
) -> QuizSessionPublic:
    """Begin an attempt at a part of homework (`part_id`; it may be left out
    where there is only one). The result is filed against it when it ends."""
    try:
        assignment, part = await assessments.assignment_for_start(assignment_id, user, part_id)
        filed = {"owner_id": user.id, "assignment_id": str(assignment.id), "part_id": str(part.id)}
        if part.deck_id is None:
            title, paper, test_id = await assessments.paper_of(part)
            session = await quiz.create_paper_session(
                title or assignment.title, paper, paper_id=str(test_id) if test_id else "", **filed
            )
        else:
            chosen = ExerciseSettings.model_validate(part.settings)
            session = await quiz.create_session(
                str(part.deck_id),
                mode=chosen.mode,
                question_count=chosen.question_count,
                # The part of the deck the teacher set, as for an attempt that syncs.
                words=chosen.words,
                options=chosen.options,
                language=chosen.meaning_languages[0] if chosen.meaning_languages else None,
                **filed,
            )
    except (AssessmentError, QuizError) as exc:
        raise _failed(exc) from exc
    await db.commit()
    return QuizSessionPublic.from_session(session)
