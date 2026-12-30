"""Statistics, as the API returns them.

One report shape (``StatsReport``) serves a learner's own page, the teacher's
view of one student and the teacher's view of a class; the class adds the
student table and the kanji to revisit. ``TestStats`` is a test's question
analysis.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.models.classroom import ClassStudy

KanjiStatus = Literal["weak", "learning", "strong", "few"]
StudentFlag = Literal["inactive", "low", "dropping"]


class Thresholds(BaseModel):
    """The rules the report was judged by, so the page can explain them."""

    #: Answers before a kanji or word is judged at all.
    min_answers: int
    #: Below this accuracy: weak.
    weak: float
    #: At or above this accuracy: strong.
    strong: float
    #: A class's kanji to revisit: at least this share of the students who
    #: practised it are weak on it.
    revisit_share: float
    #: A student is weak on a kanji from this many of their own answers.
    min_student_answers: int
    #: An individual mistake (an example, a pair of words mixed up) is listed
    #: from this many repeats on.
    min_repeats: int
    #: Days without practice before a student is flagged inactive.
    inactive_days: int
    #: Days the trend compares: the last ones against the ones before.
    trend_days: int


class StatsScope(BaseModel):
    #: Days looked back; ``None`` for all time.
    days: int | None = None
    #: From when (the window's start, or the day a student joined the class).
    since: datetime | None = None
    deck_id: str | None = None
    deck_title: str | None = None
    #: A course's name per language, where it has one.
    deck_titles: dict[str, str] = {}
    #: *My progress* for a class: which one, and what it studies. A class that
    #: studies nothing yet limits nothing.
    classroom_id: str | None = None
    studies: list[ClassStudy] = []


class Subject(BaseModel):
    """Whose statistics these are."""

    kind: Literal["me", "student", "classroom"]
    id: str
    name: str
    #: A student in a class: when they joined. Nothing before counts.
    joined_at: datetime | None = None
    member_count: int | None = None


class Totals(BaseModel):
    answers: int = 0
    #: Average credit, 0..1. ``None`` without answers.
    accuracy: float | None = None
    #: Days with at least one answer.
    active_days: int = 0
    #: Practice sessions and handed-in tests.
    sessions: int = 0
    #: How many distinct kanji and words were asked.
    kanji: int = 0
    words: int = 0
    #: One learner only: their current streak of practised days.
    streak: int | None = None


class GameStat(BaseModel):
    """Answers given in one game, which count in no accuracy unless games are
    what the report is about."""

    app: str
    answers: int


class CardsStat(BaseModel):
    """Flash cards, which count in no accuracy: the learner marks them."""

    seen: int = 0
    #: How they were marked; only in a learner's own report.
    again: int | None = None
    hard: int | None = None
    good: int | None = None


class SeriesPoint(BaseModel):
    start: date
    answers: int = 0
    accuracy: float | None = None


class ModeStat(BaseModel):
    mode: str
    answers: int
    accuracy: float | None


class KanjiStat(BaseModel):
    kanji: str
    answers: int
    #: Accuracy for this kanji: an answer whose mistake fell on another kanji
    #: of the word counts as right here.
    accuracy: float
    #: Answers whose mistake fell on this kanji.
    blamed: int
    status: KanjiStatus
    last_at: datetime
    #: Mistake kinds that fell on this kanji, with counts.
    mistakes: dict[str, int] = {}
    #: A class: how many students practised it, and how many are weak on it.
    students: int = 1
    struggling: int = 0
    #: With a course chosen: the lesson that teaches it.
    lesson: str | None = None


class WordStat(BaseModel):
    #: The KanjiBase id, or the word itself for a word from a file.
    key: str
    #: What was asked, as an answer names it (``app.exercises.items``).
    item: str | None = None
    word: str
    reading: str
    meaning: str
    kanji: list[str]
    answers: int
    accuracy: float
    status: KanjiStatus
    #: The most common wrong answer, and how often it was given.
    typical_wrong: str | None = None
    typical_wrong_count: int = 0
    #: Mistake kinds made on it, with counts.
    mistakes: dict[str, int] = {}


class MistakeExample(BaseModel):
    word: str
    expected: str
    given: str
    count: int = 1


class MistakeStat(BaseModel):
    kind: str
    count: int
    #: Students who made it (a class).
    students: int = 1
    examples: list[MistakeExample] = []


class Confusion(BaseModel):
    word: str
    #: The word's item; none for a test's question.
    item: str | None = None
    confused_with: str
    count: int
    #: Why the two are confusable: ``shared_kanji``, ``same_reading`` or
    #: ``other_choice``.
    kind: str
    students: int = 1


class LessonStat(BaseModel):
    key: str
    name: str
    names: dict[str, str] = {}
    position: int
    kanji_count: int
    #: Kanji of the lesson asked at least once.
    practised: int
    answers: int
    accuracy: float | None
    weak: int = 0


class StudentRow(BaseModel):
    student_id: str
    display_name: str
    username: str
    joined_at: datetime
    #: Within the chosen window.
    answers: int = 0
    accuracy: float | None = None
    active_days: int = 0
    #: Since joining, whatever the window.
    last_at: datetime | None = None
    #: Accuracy in the last ``trend_days`` and in the ones before.
    recent_accuracy: float | None = None
    previous_accuracy: float | None = None
    weak_kanji: int = 0
    flags: list[StudentFlag] = []


class StatsReport(BaseModel):
    subject: Subject
    scope: StatsScope
    thresholds: Thresholds
    totals: Totals
    cards: CardsStat = CardsStat()
    games: list[GameStat] = []
    #: ``day`` or ``week``.
    bucket: Literal["day", "week"]
    series: list[SeriesPoint]
    modes: list[ModeStat]
    kanji: list[KanjiStat]
    words: list[WordStat]
    mistakes: list[MistakeStat]
    confusions: list[Confusion]
    lessons: list[LessonStat] = []
    #: A class only.
    students: list[StudentRow] | None = None
    #: A class only: kanji many of its students are weak on, worst first.
    revisit: list[str] | None = None


class WrongAnswer(BaseModel):
    given: str
    count: int


class QuestionStat(BaseModel):
    question_id: str
    position: int
    prompt: str
    answer_type: str
    points: float
    #: The right option, or the model answer.
    answer: str
    answers: int = 0
    #: Average credit, 0..1.
    average: float | None = None
    #: Share fully right.
    full_rate: float | None = None
    wrong_answers: list[WrongAnswer] = []
    kanji: list[str] = []


class TestStats(BaseModel):
    test_id: str
    title: str
    #: Handed-in papers, and how many students they came from.
    submissions: int
    students: int
    questions: list[QuestionStat]
