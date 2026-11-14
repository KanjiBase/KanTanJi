"""Domain models for classrooms, teacher-written tests and homework."""

from __future__ import annotations

import enum
from datetime import datetime

from pydantic import BaseModel, Field


class AnswerType(str, enum.Enum):
    choice = "choice"
    text = "text"


class AssignmentKind(str, enum.Enum):
    deck_practice = "deck_practice"
    test = "test"


class ClassroomMember(BaseModel):
    student_id: str
    username: str
    display_name: str
    joined_at: datetime


class Classroom(BaseModel):
    id: str
    name: str
    description: str = ""
    teacher_id: str
    teacher_name: str
    #: Only ever sent to the teacher who owns the class.
    join_code: str | None = None
    archived: bool = False
    member_count: int = 0
    assignment_count: int = 0
    created_at: datetime


class ClassroomDetail(Classroom):
    members: list[ClassroomMember] = []
    #: Public ids of the decks shared with this class.
    deck_ids: list[str] = []


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------
class TestOption(BaseModel):
    id: str
    text: str
    #: Withheld from students until they have answered.
    is_correct: bool | None = None


class AcceptedAnswer(BaseModel):
    """One more answer a typed question accepts."""

    text: str
    #: A regular expression matched against the whole answer, rather than
    #: text compared the way the model answer is.
    is_pattern: bool = False


class TestQuestion(BaseModel):
    id: str
    position: int
    answer_type: AnswerType
    prompt: str
    prompt_note: str = ""
    points: float = 1.0
    options: list[TestOption] = []
    #: Withheld from students, like everything below.
    expected_text: str | None = None
    #: The model answer in kana, also accepted. ``None``: not asked for.
    kana_answer: str | None = None
    accepted_answers: list[AcceptedAnswer] = []


class Test(BaseModel):
    id: str
    title: str
    description: str = ""
    teacher_id: str
    #: Every class this test has been set for. Empty means it is a template.
    classroom_ids: list[str] = []
    classroom_names: list[str] = []
    question_count: int = 0
    total_points: float = 0.0
    questions: list[TestQuestion] = []
    #: When students may start it. ``None`` means "as soon as it is set".
    available_from: datetime | None = None
    #: After this nobody can start it. ``None`` means it never closes.
    due_at: datetime | None = None
    created_at: datetime

    @property
    def is_template(self) -> bool:
        """A test kept only to copy from. No class has it, so no student sees it."""
        return not self.classroom_ids

    def is_open_at(self, moment: datetime) -> bool:
        return self.available_from is None or moment >= self.available_from

    def is_closed_at(self, moment: datetime) -> bool:
        return self.due_at is not None and moment >= self.due_at


class TestResultSummary(BaseModel):
    """One student's standing on one test.

    Deliberately not `SubmissionSummary`: that carries a pass mark and a
    lateness flag, and a test has neither — it opens at a time and is sat.
    Reusing it would mean three fields that are always meaningless.
    """

    student_id: str
    display_name: str
    attempts: int = 0
    best_score: float = 0.0
    max_score: float = 0.0
    last_submitted_at: datetime | None = None


class TestForTeacher(Test):
    """A test as its author sees it, with how the classes are doing."""

    results: list[TestResultSummary] = []
    #: Students across every class this test is set for.
    class_size: int = 0
    #: How many of them have handed it in at least once.
    sat_count: int = 0


class TestForStudent(Test):
    """A test as a student sees it, with the answer key already stripped."""

    #: False while the test exists but has not opened yet.
    is_open: bool = True
    #: True once its deadline has passed: it can no longer be started.
    is_closed: bool = False
    #: The student's best score so far, if they have sat it.
    best_score: float | None = None
    attempts: int = 0


# --------------------------------------------------------------------------
# Homework
# --------------------------------------------------------------------------
class SubmissionSummary(BaseModel):
    """One student's standing on one assignment."""

    student_id: str
    display_name: str
    attempts: int = 0
    best_score: float = 0.0
    max_score: float = 0.0
    best_pass_rate: float = 0.0
    passed: bool = False
    last_submitted_at: datetime | None = None
    late: bool = False
    #: The latest attempt was done offline and synced later, so its time — and
    #: therefore ``late`` — rests on the device's clock.
    offline: bool = False


class AttemptRecord(BaseModel):
    """One attempt by one student, for the teacher's attempt history.

    Shared by homework and tests; a test has no pass mark or lateness, so those
    fields stay ``None`` there.
    """

    submitted_at: datetime
    score: float
    max_score: float
    passed: bool | None = None
    late: bool | None = None
    offline: bool = False


class Assignment(BaseModel):
    id: str
    #: Every class it is set for (at least one). A student is only told about
    #: the ones they are in.
    classroom_ids: list[str] = []
    classroom_names: list[str] = []
    title: str
    instructions: str = ""
    kind: AssignmentKind
    deck_id: str | None = None
    deck_title: str | None = None
    mode: str | None = None
    question_count: int | None = None
    #: Course decks: the lessons it covers (``None`` = all) and the highest
    #: word importance level in play (``None`` = every word).
    lesson_keys: list[str] | None = None
    max_level: int | None = None
    #: Only words with one of these tags (``None`` = any word).
    labels: list[str] | None = None
    test_id: str | None = None
    test_title: str | None = None
    due_at: datetime | None = None
    min_pass_rate: float = Field(default=0.6, ge=0.0, le=1.0)
    created_at: datetime

    #: Filled in for a student looking at their own homework.
    my_submission: SubmissionSummary | None = None
    #: Filled in for the teacher: how the class is doing.
    submissions: list[SubmissionSummary] | None = None
    class_size: int | None = None
    passed_count: int | None = None
