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
    classroom_id: str | None = None
    questions: list[TestQuestionInput]


class UpdateTestRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    classroom_id: str | None = None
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
