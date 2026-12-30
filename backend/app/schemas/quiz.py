"""Wire format for the quiz endpoints.

The answer key is never part of a question payload -- it is only revealed in the
response to an answer submission.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.exercises.base import AnswerType, GeneratedQuestion, Skill
from app.exercises.registry import DEFAULT_MODE
from app.models.classroom import ResultsRelease, ReviewQuestion, SubmissionSummary
from app.models.curriculum import Step
from app.models.deck import RubySegment
from app.services.answer_matching import readings_shown
from app.services.kana import DiffCell, DiffStatus
from app.models.quiz import QuizSession


class QuizModeInfo(BaseModel):
    key: str
    label: str
    description: str
    answer_type: AnswerType
    #: What it trains.
    skill: Skill
    #: Switches the learner may turn on.
    options: list[str] = []


class QuizModesResponse(BaseModel):
    modes: list[QuizModeInfo]
    default_mode: str = DEFAULT_MODE


class CreateSessionRequest(BaseModel):
    deck_id: str
    mode: str = DEFAULT_MODE
    question_count: int | None = Field(default=None, ge=1, le=50)
    choice_count: int | None = Field(default=None, ge=2, le=8)


class QuestionPrompt(BaseModel):
    """What the learner is shown: the word, with furigana kept separate.

    Meaning → word shows only ``meaning``: the word is the answer, so
    ``surface``, ``reading`` and ``segments`` are left empty.
    """

    vocab_id: str
    kanji: str
    surface: str
    reading: str
    segments: list[RubySegment]
    meaning: str | None = None


class OptionPublic(BaseModel):
    id: str
    text: str
    #: Furigana of an option that is a Japanese word, to show after answering.
    segments: list[RubySegment] | None = None


class QuestionPublic(BaseModel):
    id: str
    index: int
    answer_type: AnswerType
    #: What this question is worth. 1 for generated exercises.
    points: float
    prompt: QuestionPrompt
    options: list[OptionPublic]
    #: Typed questions: ``kana`` turns romaji into kana as you type, ``text``
    #: is a plain box (a teacher's answer in Latin letters).
    typed_input: Literal["kana", "text"] = "kana"

    @classmethod
    def from_question(cls, question: GeneratedQuestion, index: int) -> "QuestionPublic":
        item = question.prompt
        if question.prompt_kind == "meaning":
            # Meaning → word: the word is the answer, so only its meaning shows.
            prompt = QuestionPrompt(
                vocab_id=item.id,
                kanji="",
                surface="",
                reading="",
                segments=[],
                meaning=question.prompt_meaning,
            )
        else:
            # A reading exercise must not leak the reading it is asking for,
            # whether it is typed or picked.
            hide_reading = question.answer_type == "text" or question.prompt_kind == "written"
            prompt = QuestionPrompt(
                vocab_id=item.id,
                kanji=item.kanji,
                surface=item.surface,
                reading="" if hide_reading else item.reading,
                segments=(
                    [RubySegment(text=item.surface)] if hide_reading else item.segments
                ),
            )
        return cls(
            id=question.id,
            index=index,
            answer_type=question.answer_type,
            points=question.points,
            prompt=prompt,
            options=[
                OptionPublic(id=o.id, text=o.text, segments=o.segments) for o in question.options
            ],
            typed_input=question.typed_input,
        )


class SessionProgress(BaseModel):
    answered: int
    #: Questions answered with full credit.
    correct: int
    #: Sum of all question scores; half points make this a float.
    score: float
    #: Points available. Equals `total` unless a teacher weighted the questions.
    max_score: float
    total: int
    finished: bool

    @classmethod
    def from_session(cls, session: QuizSession) -> "SessionProgress":
        return cls(
            answered=session.answered_count,
            correct=session.correct_count,
            score=session.score,
            max_score=session.max_score,
            total=len(session.questions),
            finished=session.is_finished,
        )


class SectionPublic(BaseModel):
    """Questions of a paper that belong together, up to the next section."""

    title: str = ""
    #: Position of its first question.
    start: int
    #: What is read or looked at with them.
    materials: list[Step] = []


class QuizSessionPublic(BaseModel):
    id: str
    deck_id: str
    deck_title: str
    mode: str
    answer_type: AnswerType
    #: Set when this session is an attempt at a piece of homework.
    assignment_id: str | None = None
    #: The part of it.
    part_id: str | None = None
    #: Of a paper.
    sections: list[SectionPublic] = []
    questions: list[QuestionPublic]
    progress: SessionProgress

    @classmethod
    def from_session(cls, session: QuizSession) -> "QuizSessionPublic":
        return cls(
            id=session.id,
            deck_id=session.deck_id,
            deck_title=session.deck_title,
            mode=session.mode,
            assignment_id=session.assignment_id,
            part_id=session.part_id,
            sections=[
                SectionPublic(title=one.title, start=one.start, materials=one.materials) for one in session.sections
            ],
            answer_type=session.questions[0].answer_type if session.questions else "choice",
            questions=[
                QuestionPublic.from_question(q, index) for index, q in enumerate(session.questions)
            ],
            progress=SessionProgress.from_session(session),
        )


class AnswerRequest(BaseModel):
    question_id: str
    #: For choice questions.
    option_id: str | None = None
    #: For text questions -- the reading the learner typed.
    text: str | None = None

    @model_validator(mode="after")
    def require_an_answer(self) -> "AnswerRequest":
        if not self.option_id and not (self.text or "").strip():
            raise ValueError("Provide either option_id or text.")
        return self


class DiffCellPublic(BaseModel):
    """One aligned character, so the client can highlight the mistakes."""

    status: DiffStatus
    expected: str | None
    actual: str | None

    @classmethod
    def from_cell(cls, cell: DiffCell) -> "DiffCellPublic":
        return cls(status=cell.status, expected=cell.expected, actual=cell.actual)


class SubmitTestRequest(BaseModel):
    """A whole paper, handed in at once."""

    answers: list[AnswerRequest] = []


class QuestionResult(BaseModel):
    """How one question of a submitted paper was marked."""

    question_id: str
    answer_type: AnswerType
    score: float
    points: float
    is_correct: bool
    selected_option_id: str | None = None
    #: Revealed only now — a test withholds it until the paper is in.
    correct_option_id: str | None = None
    submitted_text: str | None = None
    #: The accepted form the answer was compared with (the model answer when a
    #: pattern matched). Patterns themselves are never sent.
    expected_text: str | None = None
    diff: list[DiffCellPublic] = []

    @classmethod
    def from_question(cls, question: GeneratedQuestion) -> "QuestionResult":
        return cls(
            question_id=question.id,
            answer_type=question.answer_type,
            score=question.score,
            points=question.points,
            is_correct=question.is_correct,
            selected_option_id=question.answered_option_id,
            correct_option_id=question.correct_option_id,
            submitted_text=question.answered_text,
            expected_text=question.shown_answer or question.expected_text,
            diff=[DiffCellPublic.from_cell(cell) for cell in question.diff],
        )


class TestResultResponse(BaseModel):
    results: list[QuestionResult]
    progress: SessionProgress
    bamboo_awarded: int = 0
    bamboo_balance: int | None = None
    submission: SubmissionSummary | None = None
    #: The paper as it was sat and marked, for the results page: each
    #: question with its options (and the teacher's notes on the wrong ones),
    #: the answer given and the kinds of mistake. Kept with the attempt too.
    review: list[ReviewQuestion] = []
    #: A teacher's test: whether the paper may be read yet. While it may not,
    #: ``results`` and ``review`` are empty and only the score is given.
    release: ResultsRelease | None = None


class AnswerWord(BaseModel):
    """The word a meaning prompt was asking for, revealed once it is answered."""

    surface: str
    reading: str
    segments: list[RubySegment]

    @classmethod
    def of(cls, question: GeneratedQuestion) -> "AnswerWord | None":
        if question.prompt_kind != "meaning":
            return None
        item = question.prompt
        return cls(surface=item.surface, reading=item.reading, segments=item.segments)


class WordReadingPublic(BaseModel):
    """One reading of a word written the same as another, and its meaning."""

    reading: str
    meaning: str

    @classmethod
    def all_of(cls, question: GeneratedQuestion) -> "list[WordReadingPublic] | None":
        """Every reading, the one the answer was compared with first; ``None``
        for a word with one."""
        if not question.readings:
            return None
        shown = readings_shown(question.readings, question.shown_answer or question.expected_text)
        return [cls(reading=item.reading, meaning=item.meaning) for item in shown]


class AnswerResponse(BaseModel):
    question_id: str
    answer_type: AnswerType
    #: Credit earned, scaled by what the question was worth.
    score: float
    #: What the question was worth, so the client can show "2 / 2".
    points: float
    is_correct: bool

    # choice questions
    selected_option_id: str | None = None
    correct_option_id: str | None = None

    # text questions
    submitted_text: str | None = None
    expected_text: str | None = None
    diff: list[DiffCellPublic] = []
    #: Meaning prompts: the word that was asked for (its surface is hidden
    #: from the prompt), so the feedback can show it with its furigana.
    answer_word: AnswerWord | None = None
    #: Word → reading, for a word written the same as another in the deck
    #: (十分: じゅっぷん, じゅうぶん): every reading with its meaning, the one
    #: ``expected_text`` is a form of first. Any of them was right.
    readings: list[WordReadingPublic] | None = None

    progress: SessionProgress
    #: Bamboo credited for this answer (0 for guests, who have no wallet).
    bamboo_awarded: int = 0
    bamboo_balance: int | None = None
    #: Present on the final answer of a homework attempt: what was filed.
    submission: SubmissionSummary | None = None
