"""Domain models for classrooms, teacher-written tests and homework."""

from __future__ import annotations

import enum
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.curriculum import Step


class AnswerType(str, enum.Enum):
    choice = "choice"
    text = "text"


class AssignmentKind(str, enum.Enum):
    """What homework is of; ``set``: of anything but one exercise or one test."""

    deck_practice = "deck_practice"
    test = "test"
    set = "set"


class PassRule(str, enum.Enum):
    """When homework of several parts is passed."""

    #: Once each of them is.
    each = "each"
    #: Once the average of the best results reaches the pass mark.
    total = "total"


class ResultsShown(str, enum.Enum):
    """When a student may read a handed-in test paper back: the right answers,
    the teacher's notes, what went wrong. The score is shown either way."""

    #: Once the test has closed: its deadline, or the homework's. Needs one.
    on_close = "on_close"
    #: Once the student has used every attempt. Needs a limit on attempts.
    after_last_attempt = "after_last_attempt"
    #: As soon as it is handed in.
    after_submit = "after_submit"


class ResultsRelease(BaseModel):
    """Whether one student may read their papers at one test, in one place
    (the Tests tab, or one piece of homework), and if not, when they will."""

    rule: ResultsShown
    #: The papers can be read now.
    shown: bool
    #: ``on_close``: when the answers come out — the closing time plus the
    #: time a paper started before it has to be handed in.
    shown_at: datetime | None = None
    #: ``None``: no limit.
    max_attempts: int | None = None
    attempts_used: int = 0


class ClassroomMember(BaseModel):
    student_id: str
    username: str
    display_name: str
    joined_at: datetime


class ClassStudy(BaseModel):
    """A deck of a class's curriculum, and the part of it that is open: these
    lessons and these characters, or the whole deck when neither is named."""

    deck_id: str
    title: str
    #: A course's name per language, where it has one.
    titles: dict[str, str] = {}
    #: A key the deck no longer has is still listed.
    lesson_keys: list[str] | None = None
    characters: list[str] | None = None
    #: False for a course that has left the catalogue: no longer in deck lists.
    available: bool = True
    #: Of units before the one the learner starts at: known already, so only
    #: brought back, never taught as new.
    before_start: bool = False


class Ordering(BaseModel):
    deck_id: str
    title: str
    #: A course's name per language, where it has one.
    titles: dict[str, str] = {}


class Classroom(BaseModel):
    id: str
    name: str
    description: str = ""
    teacher_id: str
    teacher_name: str
    #: Only ever sent to the teacher who owns the class.
    join_code: str | None = None
    archived: bool = False
    #: What its new homework is in (``None`` = the language of the homework's course).
    meaning_language: str | None = None
    #: The deck whose order of kanji it follows, and the part of it: ``None``
    #: is from its first kanji, to its last.
    ordering: Ordering | None = None
    first_character: str | None = None
    last_character: str | None = None
    member_count: int = 0
    assignment_count: int = 0
    #: What the class studies: the decks and lessons of every unit open by now.
    studies: list[ClassStudy] = []
    #: Where it is: those of the unit it is at, or of the last one before it
    #: that has any. Practise starts here.
    current: list[ClassStudy] = []
    #: How many units its curriculum has, opened or not.
    unit_count: int = 0
    #: The unit it is at, and when the next one opens.
    unit_title: str | None = None
    next_opening_at: datetime | None = None
    #: Public ids of the decks shared with this class.
    deck_ids: list[str] = []
    #: Made from a course for anyone, gone through at one's own pace
    #: (``app.services.public_classes``). Who is in it is told to nobody.
    public: bool = False
    #: In a public class, for a learner in it: the unit they start at.
    start_unit_id: str | None = None
    created_at: datetime


class ClassroomDetail(Classroom):
    #: Only ever sent to the teacher who owns the class; empty for its students.
    members: list[ClassroomMember] = []


class PublicClass(BaseModel):
    """A public class as it is offered to anyone."""

    id: str
    name: str
    ordering: Ordering | None = None
    unit_count: int = 0
    member_count: int = 0
    #: Whether the one asking is in it.
    joined: bool = False


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------
class TestOption(BaseModel):
    id: str
    text: str
    #: Withheld from students until they have answered.
    is_correct: bool | None = None
    #: Why this option is wrong, if the teacher said. Withheld like the above.
    note: str | None = None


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


class PartResult(BaseModel):
    """How far one student is with one part of homework."""

    step_id: str
    attempts: int = 0
    best_score: float = 0.0
    max_score: float = 0.0
    best_pass_rate: float = 0.0
    #: Passed; or, of what is only looked at, marked as done.
    passed: bool = False


class WorkPart(Step):
    """A step of homework or of a test."""

    #: Of a part that has questions of its own. They are for the teacher only:
    #: a student gets them when they start.
    questions: list[TestQuestion] = []
    question_count: int | None = None
    total_points: float | None = None
    #: In homework, of a test or questions: how many times it may be handed in,
    #: and when its answers are shown.
    max_attempts: int | None = None
    results_shown: ResultsShown | None = None
    #: In homework, for a student: whether they may read their papers yet, and
    #: how far they are (none for what is not done).
    release: ResultsRelease | None = None
    result: PartResult | None = None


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
    #: Of all its parts.
    questions: list[TestQuestion] = []
    #: What it is made of. For its teacher; a student gets it when they start.
    parts: list[WorkPart] = []
    #: When students may start it. ``None`` means "as soon as it is set".
    available_from: datetime | None = None
    #: After this nobody can start it. ``None`` means it never closes.
    due_at: datetime | None = None
    #: How many times a student may hand it in, per place it is sat. ``None``: no limit.
    max_attempts: int | None = None
    #: When a student may read their paper back.
    results_shown: ResultsShown = ResultsShown.on_close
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
    #: When this student may read their papers back.
    release: ResultsRelease | None = None


# --------------------------------------------------------------------------
# A paper read back: what was asked, what was answered, how it was marked
# --------------------------------------------------------------------------
class ReviewDiffCell(BaseModel):
    """One aligned character of a typed answer against the form it was compared with."""

    status: str
    expected: str | None = None
    actual: str | None = None


class ReviewOption(BaseModel):
    id: str
    text: str
    is_correct: bool
    #: The teacher's note on why it is wrong ("" when there is none).
    note: str = ""


class ReviewQuestion(BaseModel):
    """One question of a handed-in paper, as it was sat and marked.

    Built by ``app.services.test_review`` when the paper is handed in and kept
    with the attempt as it was: editing the test later rewrites its questions,
    and must not change what the student answered.
    """

    position: int
    answer_type: AnswerType
    prompt: str
    prompt_note: str = ""
    points: float
    score: float
    is_correct: bool
    #: The options in the order the student saw them.
    options: list[ReviewOption] = []
    #: The option picked, if any.
    picked_option_id: str | None = None
    #: What was typed ("" for nothing).
    typed: str | None = None
    #: The accepted answer the typed one was compared with.
    expected_text: str | None = None
    #: The teacher's model answer, when it differs from the one compared with.
    model_answer: str | None = None
    diff: list[ReviewDiffCell] = []
    #: Kinds of mistake (``app.services.mistakes``), the same the statistics count.
    mistakes: list[str] = []


class AttemptReview(BaseModel):
    """One attempt with its paper; ``questions`` is empty for one never kept."""

    id: str
    submitted_at: datetime
    score: float
    max_score: float
    questions: list[ReviewQuestion] = []


class MyResults(BaseModel):
    """A student's own attempts at one test (sat directly or as homework), newest first.

    While ``release.shown`` is false the attempts carry their scores only: the
    papers stay on the server until the answers come out.
    """

    title: str
    attempts: list[AttemptReview] = []
    release: ResultsRelease | None = None


# --------------------------------------------------------------------------
# Homework
# --------------------------------------------------------------------------
class SubmissionSummary(BaseModel):
    """One student's standing on one assignment.

    Over several parts, the scores are the sum of the best of each, and the
    pass rate is the average of their pass rates.
    """

    student_id: str
    display_name: str
    attempts: int = 0
    best_score: float = 0.0
    max_score: float = 0.0
    best_pass_rate: float = 0.0
    passed: bool = False
    #: Every part was handed in, or marked as done.
    handed_in: bool = False
    last_submitted_at: datetime | None = None
    late: bool = False
    #: The latest attempt was done offline and synced later, so its time — and
    #: therefore ``late`` — rests on the device's clock.
    offline: bool = False
    #: Of each part that can be done.
    parts: list[PartResult] = []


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
    #: Homework: the part it was at.
    step_id: str | None = None


class Assignment(BaseModel):
    id: str
    #: Every class it is set for (at least one). A student is only told about
    #: the ones they are in.
    classroom_ids: list[str] = []
    classroom_names: list[str] = []
    title: str
    instructions: str = ""
    #: What it consists of.
    parts: list[WorkPart] = []
    pass_rule: PassRule = PassRule.each
    #: The parts are done one after another.
    in_order: bool = False
    #: Of homework that is one exercise or one test: the same as its only part
    #: says, for apps from before there were parts.
    kind: AssignmentKind
    deck_id: str | None = None
    deck_title: str | None = None
    #: A course's name per language, where it has one.
    deck_titles: dict[str, str] = {}
    mode: str | None = None
    question_count: int | None = None
    #: Course decks: the lessons it covers (``None`` = all) and the highest
    #: word importance level in play (``None`` = every word).
    lesson_keys: list[str] | None = None
    max_level: int | None = None
    #: Only words with one of these tags (``None`` = any word).
    labels: list[str] | None = None
    #: The languages meanings may be shown in (``None`` = any the deck has).
    meaning_languages: list[str] | None = None
    test_id: str | None = None
    test_title: str | None = None
    due_at: datetime | None = None
    min_pass_rate: float = Field(default=0.6, ge=0.0, le=1.0)
    created_at: datetime

    #: Homework that sets a test: the test's limit on attempts and when its
    #: answers are shown (homework counts its own attempts, and closes at its
    #: own deadline).
    max_attempts: int | None = None
    results_shown: ResultsShown | None = None
    #: Filled in for a student looking at their own homework.
    my_submission: SubmissionSummary | None = None
    #: The same, for a student: whether they may read their papers yet.
    release: ResultsRelease | None = None
    #: Filled in for the teacher: how the class is doing.
    submissions: list[SubmissionSummary] | None = None
    class_size: int | None = None
    passed_count: int | None = None
