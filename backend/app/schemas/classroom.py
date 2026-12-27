from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field, model_validator

from app.models.classroom import (
    AnswerType,
    Assignment,
    AssignmentKind,
    Classroom,
    ClassroomDetail,
    PassRule,
    PublicClass,
    ResultsShown,
)
from app.schemas.curriculum import Character, PlanRequest, StepInput


# --------------------------------------------------------------------------
# Classrooms
# --------------------------------------------------------------------------
class ClassroomListResponse(BaseModel):
    classrooms: list[Classroom]


class PublicClassListResponse(BaseModel):
    classrooms: list[PublicClass]


class StartRequest(BaseModel):
    #: The unit to start at; ``None``: the first.
    unit_id: str | None = Field(default=None, max_length=64)
    #: Or the kanji to start from: the first unit about it. A student does not
    #: know the kanji of the units that have not opened to them.
    character: Character | None = None

    @model_validator(mode="after")
    def _one(self) -> StartRequest:
        if self.unit_id and self.character:
            raise ValueError("Say the unit or the kanji, not both.")
        return self


class OrderingInput(BaseModel):
    #: Omit for none.
    deck_id: str | None = Field(default=None, max_length=128)
    #: Left out: from its first kanji, to its last.
    first_character: Character | None = None
    last_character: Character | None = None


class CreateClassroomRequest(BaseModel):
    name: str = Field(min_length=1, max_length=96)
    description: str = ""
    #: The language its homework is in by default.
    meaning_language: str | None = Field(default=None, min_length=1, max_length=16)
    #: Whose order of kanji it follows.
    ordering: OrderingInput | None = None
    #: The units to start with.
    plan: PlanRequest | None = None


class UpdateClassroomRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=96)
    description: str | None = None
    archived: bool | None = None
    #: For homework set from now on; what is set keeps its own languages.
    meaning_language: str | None = Field(default=None, min_length=1, max_length=16)
    #: Replaces the whole of it; one without a deck is none.
    ordering: OrderingInput | None = None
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
    #: Optional: why this option is wrong, shown to students once they hand in.
    note: str = Field(default="", max_length=500)


class AcceptedAnswerInput(BaseModel):
    #: Blank rows are dropped rather than refused: an editor keeps one spare.
    text: str = ""
    is_pattern: bool = False


class TestQuestionInput(BaseModel):
    answer_type: AnswerType = AnswerType.choice
    prompt: str = Field(min_length=1)
    prompt_note: str = ""
    #: Required for `text` questions: the model answer, shown to students once
    #: the paper is in. Graded like the reading exercise, so an answer one
    #: character off still earns half the points.
    expected_text: str | None = None
    #: Also accept the model answer written in kana. Leave `kana_answer` empty
    #: and the server works it out from the library.
    accept_kana: bool = False
    kana_answer: str | None = None
    #: Further accepted answers, plain or regular expressions.
    accepted_answers: list[AcceptedAnswerInput] = []
    points: float = Field(default=1.0, gt=0, le=100)
    options: list[TestOptionInput] = []


class PartInput(StepInput):
    """A step of homework or of a test. Dates and conditions are a unit's: here
    they have no say."""

    #: Of a part it has already; left out for a new one.
    id: str | None = Field(default=None, max_length=64)
    #: Its own questions, for the kind that has them. Left out: as they are.
    questions: list[TestQuestionInput] | None = None


_Parts = Annotated[list[PartInput], Field(min_length=1, max_length=50)]


class DrawRequest(BaseModel):
    """Questions an exercise would ask of a deck."""

    deck_id: str = Field(max_length=128)
    #: As a step of kind ``exercise`` has them.
    settings: dict[str, Any] = Field(max_length=20)


class DrawnQuestions(BaseModel):
    questions: list[TestQuestionInput]


class AnswerPreviewRequest(BaseModel):
    """A typed question being written, and optionally an answer to try on it."""

    expected_text: str = ""
    accept_kana: bool = False
    kana_answer: str | None = None
    accepted_answers: list[AcceptedAnswerInput] = []
    sample: str | None = Field(default=None, max_length=256)


class GuessedReadingPublic(BaseModel):
    character: str
    reading: str


class PatternProblem(BaseModel):
    #: Position in `accepted_answers`, from 0.
    index: int
    message: str


class SamplePreview(BaseModel):
    #: 1, 0.5 or 0.
    credit: float
    #: model | kana | accepted | pattern: the form it was compared with.
    matched_by: str
    #: Position in `accepted_answers`, for `accepted` and `pattern`.
    matched_index: int | None = None
    #: The right answer a student would be shown.
    compared_with: str


class AnswerPreviewResponse(BaseModel):
    #: Whether the model answer has kanji at all; without, there is no kana form.
    has_kanji: bool
    #: The kana form the server would use, or `None` when a kanji's reading
    #: is not known (then it is listed in `unknown`).
    kana_form: str | None = None
    #: Kanji outside any known word, whose reading was guessed.
    guessed: list[GuessedReadingPublic] = []
    unknown: list[str] = []
    pattern_problems: list[PatternProblem] = []
    sample: SamplePreview | None = None


class CreateTestRequest(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    description: str = ""
    #: Every class to set this test for. Empty saves it as a template.
    classroom_ids: list[str] = []
    #: When students may start it. ``None`` opens it straight away.
    available_from: datetime | None = None
    #: After this nobody can start it. ``None``: it never closes.
    due_at: datetime | None = None
    #: How many times a student may hand it in. ``None``: no limit.
    max_attempts: int | None = Field(default=None, ge=1, le=100)
    #: When students may read their papers back. Shown on closing unless the
    #: teacher says otherwise, which needs a deadline: forgetting one is
    #: refused, so the teacher is told rather than the answers never coming out.
    results_shown: ResultsShown = ResultsShown.on_close
    #: The unit of one of its classes to put it in; it opens with that unit.
    unit_id: str | None = None
    #: What it is made of; or only ``questions``, which make one part.
    parts: _Parts | None = None
    questions: list[TestQuestionInput] = []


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
    due_at: datetime | None = None
    #: The same for the deadline.
    clear_due_at: bool = False
    max_attempts: int | None = Field(default=None, ge=1, le=100)
    #: Set to remove the limit on attempts.
    clear_max_attempts: bool = False
    results_shown: ResultsShown | None = None
    parts: _Parts | None = None
    #: Instead of ``parts``, for a test that is nothing but questions.
    questions: list[TestQuestionInput] | None = None


class TestListResponse(BaseModel):
    tests: list[dict]


# --------------------------------------------------------------------------
# Homework
# --------------------------------------------------------------------------
class CreateAssignmentRequest(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    instructions: str = ""
    #: Every class to set it for (`POST /assignments`). On
    #: `POST /classrooms/{id}/assignments` the class in the path is used instead.
    classroom_ids: list[str] = []
    #: What it consists of; or ``kind`` with the fields below it, for one
    #: exercise or one test.
    parts: _Parts | None = None
    pass_rule: PassRule = PassRule.each
    in_order: bool = False
    kind: AssignmentKind | None = None
    #: deck_practice
    deck_id: str | None = None
    mode: str | None = None
    question_count: int | None = Field(default=None, ge=1, le=50)
    #: Course decks: the lessons to practise (omit for all of them) and the
    #: highest word importance level (omit for every word).
    lesson_keys: list[str] | None = Field(default=None, max_length=200)
    max_level: int | None = Field(default=None, ge=0, le=2)
    #: Only words with one of these tags (omit for any word).
    labels: list[str] | None = Field(default=None, max_length=50)
    #: The languages a student may see the meanings in (omit for the languages of
    #: its classes that the deck has, else the one its courses are written in).
    meaning_languages: list[Annotated[str, Field(max_length=16)]] | None = Field(default=None, min_length=1, max_length=50)
    #: test
    test_id: str | None = None
    due_at: datetime | None = None
    min_pass_rate: float = Field(default=0.6, ge=0.0, le=1.0)
    #: The unit of one of its classes to put it in; it opens with that unit.
    unit_id: str | None = None


class UpdateAssignmentRequest(BaseModel):
    """Every field is optional; omitted ones are left alone.

    `parts` replaces what it consists of. `kind` does the same for homework of
    one exercise or one test: the deck, exercise type, lessons, length or test
    are all replaced by the fields sent with it.
    """

    title: str | None = Field(default=None, min_length=1, max_length=128)
    instructions: str | None = None
    #: At least one; homework has no template form.
    classroom_ids: list[str] | None = None
    parts: _Parts | None = None
    pass_rule: PassRule | None = None
    in_order: bool | None = None
    kind: AssignmentKind | None = None
    deck_id: str | None = None
    mode: str | None = None
    question_count: int | None = Field(default=None, ge=1, le=50)
    lesson_keys: list[str] | None = Field(default=None, max_length=200)
    max_level: int | None = Field(default=None, ge=0, le=2)
    labels: list[str] | None = Field(default=None, max_length=50)
    meaning_languages: list[Annotated[str, Field(max_length=16)]] | None = Field(default=None, min_length=1, max_length=50)
    test_id: str | None = None
    due_at: datetime | None = None
    #: Set when the deadline should be removed.
    clear_due_at: bool = False
    min_pass_rate: float | None = Field(default=None, ge=0.0, le=1.0)


class AssignmentListResponse(BaseModel):
    assignments: list[Assignment]
