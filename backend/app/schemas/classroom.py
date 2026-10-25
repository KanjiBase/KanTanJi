from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.classroom import AnswerType, Assignment, AssignmentKind, Classroom, ClassroomDetail


# --------------------------------------------------------------------------
# Classrooms
# --------------------------------------------------------------------------
class ClassroomListResponse(BaseModel):
    classrooms: list[Classroom]


class CreateClassroomRequest(BaseModel):
    name: str = Field(min_length=1, max_length=96)
    description: str = ""


class UpdateClassroomRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=96)
    description: str | None = None
    archived: bool | None = None
    #: Issues a new join code, locking out anyone holding the old one.
    regenerate_code: bool = False


class JoinClassroomRequest(BaseModel):
    join_code: str = Field(min_length=4, max_length=12)


class ClassroomDetailResponse(ClassroomDetail):
    """Same shape as the domain model; the join code is already withheld
    from anyone who is not the teacher."""


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------
class TestOptionInput(BaseModel):
    text: str = Field(min_length=1)
    is_correct: bool = False


class TestQuestionInput(BaseModel):
    answer_type: AnswerType = AnswerType.choice
    prompt: str = Field(min_length=1)
    prompt_note: str = ""
    #: Required for `text` questions; graded like the reading exercise, so an
    #: answer one character off still earns half the points.
    expected_text: str | None = None
    points: float = Field(default=1.0, gt=0, le=100)
    options: list[TestOptionInput] = []


class CreateTestRequest(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    description: str = ""
    #: Every class to set this test for. Empty saves it as a template.
    classroom_ids: list[str] = []
    #: When students may start it. ``None`` opens it straight away.
    available_from: datetime | None = None
    questions: list[TestQuestionInput]


class UpdateTestRequest(BaseModel):
    """Every field is optional; omitted ones are left alone.

    `classroom_ids` and `available_from` are the exception to "omitted means
    unchanged" in one direction only: passing `[]` or `null` is a real value
    (make it a template / open it immediately), which is why they are separate
    from not passing them at all.
    """

    title: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    classroom_ids: list[str] | None = None
    available_from: datetime | None = None
    #: Set when `available_from` of `null` means "clear it" rather than "skip".
    clear_available_from: bool = False
    questions: list[TestQuestionInput] | None = None


class TestListResponse(BaseModel):
    tests: list[dict]


# --------------------------------------------------------------------------
# Homework
# --------------------------------------------------------------------------
class CreateAssignmentRequest(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    instructions: str = ""
    kind: AssignmentKind
    #: deck_practice
    deck_id: str | None = None
    mode: str | None = None
    question_count: int | None = Field(default=None, ge=1, le=50)
    #: Course decks: the lessons to practise (omit for all of them) and the
    #: highest word importance level (omit for every word).
    lesson_keys: list[str] | None = Field(default=None, max_length=200)
    max_level: int | None = Field(default=None, ge=0, le=2)
    #: test
    test_id: str | None = None
    due_at: datetime | None = None
    min_pass_rate: float = Field(default=0.6, ge=0.0, le=1.0)


class UpdateAssignmentRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=128)
    instructions: str | None = None
    due_at: datetime | None = None
    min_pass_rate: float | None = Field(default=None, ge=0.0, le=1.0)


class AssignmentListResponse(BaseModel):
    assignments: list[Assignment]
