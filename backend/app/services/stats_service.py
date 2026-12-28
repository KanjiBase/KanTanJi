"""Statistics: how well someone — or a whole class — is doing.

Everything is aggregated on the fly from ``answer_events`` (one row per graded
answer, see ``StatsRecorder``). A student answers a few thousand questions a
year, so even a class over all time is a few hundred thousand rows, which
Postgres groups faster than any rollup table could be kept correct. There is
therefore no second copy of the data to drift.

**Who sees what.**

* A learner sees all their own answers.
* A teacher sees, per class they own, the answers of its **current** members
  given **since they joined** it. A student who leaves drops out; one who
  rejoins counts from the new day. Students are told so when they join.
* A test's question analysis is for its author, over every paper handed in.

**How a kanji is judged.** An answer counts for every kanji of the word, but a
mistake only against the kanji it fell on (``blamed``): 一年生 read
いちねんしょう is a wrong answer for 生 and a right one for 一 and 年. From
``MIN_ANSWERS`` answers on, below ``WEAK`` is weak and from ``STRONG`` strong.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import models
from app.exercises.items import ref_of
from app.exercises.registry import available_exercises
from app.models.classroom import Classroom
from app.models.deck import Deck
from app.models.user import User
from app.repositories.classroom_repository import ClassroomRepository, as_uuid
from app.schemas.stats import (
    CardsStat,
    GameStat,
    Confusion,
    KanjiStat,
    LessonStat,
    MistakeExample,
    MistakeStat,
    ModeStat,
    QuestionStat,
    SeriesPoint,
    StatsReport,
    StatsScope,
    StudentRow,
    Subject,
    TestStats,
    Thresholds,
    Totals,
    WordStat,
    WrongAnswer,
)
from app.services.deck_catalog import DeckCatalog
from app.services.tag_groups import matches_tags
from app.services.mistakes import MISTAKE_KINDS, kanji_of
from app.services.unit_access import UnitAccess

# -- the rules, in one place ---------------------------------------------------
#: Answers before a kanji or word is judged at all.
MIN_ANSWERS = 5
#: Below this accuracy a kanji or word is weak; from this one on, strong.
WEAK = 0.6
STRONG = 0.9
#: A student counts as weak on a kanji from this many of their own answers.
MIN_STUDENT_ANSWERS = 3
#: A class's kanji to revisit: at least this share of the students who
#: practised it are weak on it.
REVISIT_SHARE = 1 / 3
#: Flags on a student: no practice for this many days; accuracy below this;
#: accuracy down by this much over ``TREND_DAYS``, against the days before.
INACTIVE_DAYS = 7
LOW_ACCURACY = 0.5
DROP = 0.15
TREND_DAYS = 14
#: Windows a report may look back over (``None`` = all time).
ALLOWED_DAYS = (7, 30, 90, 365)
#: Words, mistake examples and confusions listed at most.
MAX_WORDS = 400
EXAMPLES = 3
MAX_CONFUSIONS = 30
#: An individual mistake — a wrong answer given as an example of its kind, or
#: a pair of words mixed up — is listed only once made this many times. One-off
#: slips are counted in their kind's total but are noise as a list.
MIN_REPEATS = 5

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)

THRESHOLDS = Thresholds(
    min_answers=MIN_ANSWERS,
    weak=WEAK,
    strong=STRONG,
    revisit_share=REVISIT_SHARE,
    min_student_answers=MIN_STUDENT_ANSWERS,
    min_repeats=MIN_REPEATS,
    inactive_days=INACTIVE_DAYS,
    trend_days=TREND_DAYS,
)


class StatsError(Exception):
    """A report that cannot be shown to this user. Always a 404 to the client."""


@dataclass
class _Part:
    """A deck, or the lessons and characters of it that count."""

    deck: Deck
    lesson_keys: list[str] | None = None
    characters: list[str] | None = None

    @property
    def is_whole(self) -> bool:
        return self.lesson_keys is None and self.characters is None

    def covers(self, lesson: str | None, kanji: str = "") -> bool:
        return self.is_whole or lesson in (self.lesson_keys or ()) or kanji in (self.characters or ())


@dataclass(frozen=True)
class StatsFilters:
    """Which of the answers in scope to look at; ``None`` is all of them."""

    #: A lesson of the one deck chosen.
    lesson: str | None = None
    mode: str | None = None
    skill: str | None = None
    #: ``practice``, ``homework`` or ``test``.
    source: str | None = None
    #: Tags of the words of the decks in scope (``app.services.tag_groups``).
    tags: tuple[str, ...] = ()


@dataclass
class _Scope:
    """Whose answers, from when, and about which kanji."""

    #: (user id, earliest answer that counts) per learner.
    users: list[tuple[uuid.UUID, datetime]]
    window_start: datetime | None
    #: Only what these teach; none = everything.
    parts: list[_Part]
    filters: StatsFilters = field(default_factory=StatsFilters)

    @property
    def unfiltered(self) -> _Scope:
        """The same, for what is said about the person: that they practised."""
        return replace(self, filters=StatsFilters())

    @property
    def only(self) -> _Part | None:
        """The one deck in question, whose lessons can be told apart."""
        parts = self.taught
        return parts[0] if len(parts) == 1 else None

    @property
    def taught(self) -> list[_Part]:
        if self.filters.lesson is None:
            return self.parts
        return [replace(part, lesson_keys=[self.filters.lesson]) for part in self.parts]

    def params(self, *, windowed: bool = True) -> dict:
        start = self.window_start if windowed else None
        parts, filters = self.taught, self.filters
        entries = [(part, entry) for part in parts for entry in part.deck.entries]
        return {
            "uids": [user for user, _ in self.users],
            "sinces": [max(since, start) if start else since for _, since in self.users],
            "deck_filter": bool(self.parts),
            "deck_kanji": sorted(
                {entry.kanji for part, entry in entries if entry.kanji and part.covers(entry.lesson, entry.kanji)}
            ),
            "whole_decks": [part.deck.db_id for part in parts if part.is_whole],
            # Words without kanji: of some lessons, only the word tells them apart.
            "deck_items": sorted(
                {
                    str(ref_of(word))
                    for part, entry in entries
                    if entry.kana and not part.is_whole
                    for word in entry.vocab
                    if part.covers(entry.lesson_of(word))
                }
            ),
            "mode": filters.mode,
            "skill": filters.skill,
            "source": filters.source,
            "tag_filter": bool(filters.tags),
            "tag_items": sorted(
                {
                    str(ref_of(word))
                    for _, entry in entries
                    for word in entry.vocab
                    if filters.tags and matches_tags(word.labels, filters.tags)
                }
            ),
        }


#: The answers in scope, as CTEs every query starts from. ``ev`` is what the
#: app graded, which says how good somebody is; ``every`` has the flash cards
#: learners marked themselves too, and says only whether they practised.
#: ``aside`` marks what says nothing of how good somebody is: flash cards, a
#: pick between two, and games, which are shown apart (a game is played for
#: fun, often fast) unless games are what was asked for.
_EVENTS = """
WITH scope AS (
    SELECT * FROM unnest(CAST(:uids AS uuid[]), CAST(:sinces AS timestamptz[])) AS s(uid, since)
),
every AS (
    SELECT e.*,
           (e.self_graded OR NOT e.moves_schedule
            OR (e.source = 'game' AND CAST(:source AS text) IS DISTINCT FROM 'game')) AS aside
    FROM answer_events e
    JOIN scope ON e.user_id = scope.uid AND e.answered_at >= scope.since
    WHERE (NOT CAST(:deck_filter AS boolean)
           OR e.kanji && CAST(:deck_kanji AS text[])
           OR e.deck_id = ANY(CAST(:whole_decks AS uuid[]))
           OR e.item = ANY(CAST(:deck_items AS text[])))
      AND (CAST(:mode AS text) IS NULL OR e.mode = :mode)
      AND (CAST(:skill AS text) IS NULL OR e.skill = :skill)
      AND (CAST(:source AS text) IS NULL OR e.source = :source)
      AND (NOT CAST(:tag_filter AS boolean) OR e.item = ANY(CAST(:tag_items AS text[])))
),
ev AS (SELECT * FROM every WHERE NOT aside)
"""
#: Limits an unnested kanji ``k`` to the chosen deck's.
_IN_DECK = "(NOT CAST(:deck_filter AS boolean) OR k = ANY(CAST(:deck_kanji AS text[])))"
#: Words, as distinct from a test's questions.
_WORDS_ONLY = "mode <> 'test'"


class StatsService:
    def __init__(
        self,
        session: AsyncSession,
        classrooms: ClassroomRepository,
        catalog: DeckCatalog,
        access: UnitAccess,
    ) -> None:
        self._session = session
        self._classrooms = classrooms
        self._catalog = catalog
        self._access = access

    # -- entry points ----------------------------------------------------------
    async def for_me(
        self,
        user: User,
        *,
        days: int | None,
        deck_id: str | None,
        classroom_id: str | None = None,
        filters: StatsFilters = StatsFilters(),
    ) -> StatsReport:
        """Everything, or only one deck's, or only what one of your classes studies."""
        subject = Subject(kind="me", id=user.id, name=user.display_name)
        me = [(uuid.UUID(user.id), _EPOCH)]
        if classroom_id is None:
            scope = _Scope(me, _window(days), await self._parts(deck_id, user), filters)
            return await self._report(subject, scope, days, single=True)
        classroom = await self._joined(classroom_id, user)
        parts = [
            _Part(await self._deck(study.deck_id, user), study.lesson_keys, study.characters)
            for study in classroom.studies
        ]
        report = await self._report(subject, _Scope(me, _window(days), parts, filters), days, single=True)
        report.scope = report.scope.model_copy(
            update={
                "classroom_id": classroom.id, "studies": classroom.studies,
                "deck_id": None, "deck_title": None, "deck_titles": {},
            }
        )
        return report

    async def for_student(
        self,
        teacher: User,
        classroom_id: str,
        student_id: str,
        *,
        days: int | None,
        deck_id: str | None,
        filters: StatsFilters = StatsFilters(),
    ) -> StatsReport:
        classroom = await self._owned(classroom_id, teacher)
        member = next((m for m in classroom.members if str(m.student_id) == student_id), None)
        if member is None:
            raise StatsError("That student is not in this class.")
        parts = await self._parts(deck_id, teacher)
        scope = _Scope([(member.student_id, _aware(member.joined_at))], _window(days), parts, filters)
        subject = Subject(
            kind="student",
            id=str(member.student_id),
            name=member.student.display_name,
            joined_at=member.joined_at,
        )
        return await self._report(subject, scope, days, single=True)

    async def for_classroom(
        self,
        teacher: User,
        classroom_id: str,
        *,
        days: int | None,
        deck_id: str | None,
        filters: StatsFilters = StatsFilters(),
    ) -> StatsReport:
        classroom = await self._owned(classroom_id, teacher)
        parts = await self._parts(deck_id, teacher)
        members = sorted(classroom.members, key=lambda m: m.student.display_name.lower())
        scope = _Scope(
            [(m.student_id, _aware(m.joined_at)) for m in members], _window(days), parts, filters
        )
        subject = Subject(
            kind="classroom",
            id=str(classroom.id),
            name=classroom.name,
            member_count=len(members),
        )
        report = await self._report(subject, scope, days, single=False)
        report.students = await self._students(scope, members, report)
        report.revisit = [
            stat.kanji
            for stat in sorted(
                (s for s in report.kanji if s.struggling and s.struggling / s.students >= REVISIT_SHARE),
                key=lambda s: (-s.struggling, s.accuracy),
            )
        ]
        return report

    async def for_test(self, teacher: User, test_id: str) -> TestStats:
        parsed = as_uuid(test_id)
        test = (
            await self._session.scalar(
                select(models.Test)
                .where(models.Test.id == parsed)
                .options(
                    selectinload(models.Test.parts)
                    .selectinload(models.Step.questions)
                    .selectinload(models.TestQuestion.options)
                )
            )
            if parsed
            else None
        )
        if test is None or str(test.teacher_id) != teacher.id:
            raise StatsError("Test was not found.")

        rows = (
            await self._session.execute(
                text(
                    """
                    SELECT question_id, count(*) AS n, avg(credit) AS average,
                           avg(CASE WHEN credit >= 1 THEN 1.0 ELSE 0.0 END) AS full_rate
                    FROM answer_events WHERE test_id = :test GROUP BY question_id
                    """
                ),
                {"test": test.id},
            )
        ).all()
        per_question = {row.question_id: row for row in rows}
        wrong: dict[uuid.UUID, list[WrongAnswer]] = defaultdict(list)
        for row in (
            await self._session.execute(
                text(
                    """
                    SELECT question_id, given, count(*) AS n FROM answer_events
                    WHERE test_id = :test AND credit < 1
                    GROUP BY question_id, given ORDER BY n DESC, given
                    """
                ),
                {"test": test.id},
            )
        ).all():
            if len(wrong[row.question_id]) < EXAMPLES:
                wrong[row.question_id].append(WrongAnswer(given=row.given, count=row.n))
        totals = (
            await self._session.execute(
                text(
                    "SELECT count(DISTINCT attempt_id) AS papers, count(DISTINCT user_id) AS people "
                    "FROM answer_events WHERE test_id = :test"
                ),
                {"test": test.id},
            )
        ).one()

        questions = []
        for position, question in enumerate(test.questions):
            row = per_question.get(question.id)
            right = next((o.text for o in question.options if o.is_correct), "")
            answer = question.expected_text or right
            questions.append(
                QuestionStat(
                    question_id=str(question.id),
                    position=position,
                    prompt=question.prompt,
                    answer_type=question.answer_type.value,
                    points=question.points,
                    answer=answer,
                    answers=row.n if row else 0,
                    average=float(row.average) if row else None,
                    full_rate=float(row.full_rate) if row else None,
                    wrong_answers=wrong.get(question.id, []),
                    kanji=kanji_of(question.prompt, answer),
                )
            )
        return TestStats(
            test_id=str(test.id),
            title=test.title,
            submissions=totals.papers,
            students=totals.people,
            questions=questions,
        )

    # -- access ----------------------------------------------------------------
    async def _owned(self, classroom_id: str, teacher: User) -> models.Classroom:
        classroom = await self._classrooms.get(classroom_id)
        if classroom is None or str(classroom.teacher_id) != teacher.id:
            raise StatsError("Class was not found.")
        return classroom

    async def _joined(self, classroom_id: str, user: User) -> Classroom:
        """A class the user is in, or teaches."""
        row = await self._classrooms.get(classroom_id)
        user_id = uuid.UUID(user.id)
        if row is None or not (
            row.teacher_id == user_id or await self._classrooms.is_member(row.id, user_id)
        ):
            raise StatsError("Class was not found.")
        access = None if row.teacher_id == user_id else await self._access.of([row.id], user)
        [classroom] = await self._classrooms.to_domain([row], include_code=False, access=access)
        return classroom

    async def _parts(self, deck_id: str | None, viewer: User) -> list[_Part]:
        return [_Part(await self._deck(deck_id, viewer))] if deck_id else []

    async def _deck(self, deck_id: str, viewer: User) -> Deck:
        deck = await self._catalog.resolve(deck_id, viewer.id)
        if deck is None:
            raise StatsError("That deck was not found.")
        return deck

    # -- the report --------------------------------------------------------------
    async def _report(
        self, subject: Subject, scope: _Scope, days: int | None, *, single: bool
    ) -> StatsReport:
        params = scope.params()
        totals = await self._totals(params)
        if single:
            totals.streak = await self._streak(scope)
        bucket = "day" if days is not None and days <= 31 else "week"
        only = scope.only
        deck = only.deck if only else None
        kanji = await self._kanji(params, deck)
        report = StatsReport(
            subject=subject,
            scope=StatsScope(
                days=days,
                since=scope.window_start,
                deck_id=deck.id if deck else None,
                deck_title=deck.title if deck else None,
                deck_titles=deck.titles if deck else {},
            ),
            thresholds=THRESHOLDS,
            totals=totals,
            cards=await self._cards(params, split=subject.kind == "me"),
            games=await self._games(params),
            bucket=bucket,
            series=await self._series(params, bucket, scope.window_start),
            modes=await self._modes(params),
            kanji=kanji,
            words=await self._words(params),
            # A student's own examples leave a test's out: they would show its
            # answers, which the test may not have shown yet.
            mistakes=await self._mistakes(params, test_examples=subject.kind != "me"),
            confusions=await self._confusions(params),
            lessons=_lessons(only, kanji),
        )
        return report

    async def _rows(self, sql: str, params: dict) -> list:
        return list((await self._session.execute(text(_EVENTS + sql), params)).all())

    async def _totals(self, params: dict) -> Totals:
        row = (
            await self._rows(
                f"""
                SELECT count(*) FILTER (WHERE NOT aside) AS n,
                       avg(credit) FILTER (WHERE NOT aside) AS accuracy,
                       count(DISTINCT date_trunc('day', answered_at AT TIME ZONE 'UTC')) AS days,
                       count(DISTINCT attempt_id) AS sessions,
                       count(DISTINCT coalesce(kb_entity_id, word)) FILTER (WHERE {_WORDS_ONLY} AND NOT aside) AS words
                FROM every
                """,
                params,
            )
        )[0]
        kanji = (
            await self._rows(
                f"SELECT count(DISTINCT k) AS n FROM ev, unnest(ev.kanji) AS k WHERE {_IN_DECK}",
                params,
            )
        )[0]
        return Totals(
            answers=row.n,
            accuracy=_float(row.accuracy),
            active_days=row.days,
            sessions=row.sessions,
            words=row.words,
            kanji=kanji.n,
        )

    async def _cards(self, params: dict, *, split: bool) -> CardsStat:
        """The flash cards looked at. How they were marked is told to the learner
        alone: with a teacher watching, "not yet" would not be free to say."""
        [row] = await self._rows(
            """
            SELECT count(*) AS n, count(*) FILTER (WHERE credit <= 0) AS again,
                   count(*) FILTER (WHERE credit > 0 AND credit < 1) AS hard,
                   count(*) FILTER (WHERE credit >= 1) AS good
            FROM every WHERE self_graded
            """,
            params,
        )
        ratings = {"again": row.again, "hard": row.hard, "good": row.good} if split else {}
        return CardsStat(seen=row.n, **ratings)

    async def _games(self, params: dict) -> list[GameStat]:
        rows = await self._rows(
            "SELECT app, count(*) AS n FROM every WHERE source = 'game' GROUP BY app ORDER BY n DESC, app",
            params,
        )
        return [GameStat(app=row.app or "", answers=row.n) for row in rows]

    async def _streak(self, scope: _Scope) -> int:
        """Days in a row with at least one answer, up to today or yesterday."""
        rows = await self._rows(
            "SELECT DISTINCT (answered_at AT TIME ZONE 'UTC')::date AS day FROM every ORDER BY day DESC LIMIT 400",
            scope.unfiltered.params(windowed=False),
        )
        days = [row.day for row in rows]
        today = datetime.now(timezone.utc).date()
        if not days or days[0] < today - timedelta(days=1):
            return 0
        streak, expected = 0, days[0]
        for day in days:
            if day != expected:
                break
            streak += 1
            expected = day - timedelta(days=1)
        return streak

    async def _series(
        self, params: dict, bucket: str, window_start: datetime | None
    ) -> list[SeriesPoint]:
        rows = await self._rows(
            """
            SELECT date_trunc(:bucket, answered_at AT TIME ZONE 'UTC')::date AS start,
                   count(*) AS n, avg(credit) AS accuracy
            FROM ev GROUP BY 1 ORDER BY 1
            """,
            {**params, "bucket": bucket},
        )
        found = {row.start: row for row in rows}
        today = datetime.now(timezone.utc).date()
        step = timedelta(days=1 if bucket == "day" else 7)
        end = today if bucket == "day" else today - timedelta(days=today.weekday())
        if window_start is not None:
            first = window_start.date()
        elif rows:
            first = rows[0].start
        else:
            first = end - 11 * step
        if bucket == "week":
            first -= timedelta(days=first.weekday())
            # A long history is shown as its last year of weeks.
            first = max(first, end - 51 * step)
        points: list[SeriesPoint] = []
        current = first
        while current <= end:
            row = found.get(current)
            points.append(
                SeriesPoint(
                    start=current,
                    answers=row.n if row else 0,
                    accuracy=_float(row.accuracy) if row else None,
                )
            )
            current += step
        return points

    async def _modes(self, params: dict) -> list[ModeStat]:
        rows = await self._rows(
            "SELECT mode, count(*) AS n, avg(credit) AS accuracy FROM ev GROUP BY mode ORDER BY n DESC",
            params,
        )
        return [ModeStat(mode=row.mode, answers=row.n, accuracy=_float(row.accuracy)) for row in rows]

    async def _kanji(self, params: dict, deck: Deck | None) -> list[KanjiStat]:
        per_user = await self._rows(
            f"""
            SELECT k, user_id, count(*) AS n,
                   avg(CASE WHEN k = ANY(blamed) THEN credit ELSE 1 END) AS accuracy,
                   count(*) FILTER (WHERE k = ANY(blamed)) AS blamed,
                   max(answered_at) AS last_at
            FROM ev, unnest(ev.kanji) AS k
            WHERE {_IN_DECK}
            GROUP BY k, user_id
            """,
            params,
        )
        mistakes = await self._rows(
            f"""
            SELECT k, m, count(*) AS n
            FROM ev, unnest(ev.blamed) AS k, unnest(ev.mistakes) AS m
            WHERE {_IN_DECK}
            GROUP BY k, m
            """,
            params,
        )
        by_kanji: dict[str, dict[str, int]] = defaultdict(dict)
        for row in mistakes:
            by_kanji[row.k][row.m] = row.n

        lesson_of = {e.kanji: e.lesson for e in deck.entries} if deck else {}
        grouped: dict[str, list] = defaultdict(list)
        for row in per_user:
            grouped[row.k].append(row)
        stats: list[KanjiStat] = []
        for char, rows in grouped.items():
            answers = sum(r.n for r in rows)
            accuracy = sum(float(r.accuracy) * r.n for r in rows) / answers
            struggling = sum(
                1 for r in rows if r.n >= MIN_STUDENT_ANSWERS and float(r.accuracy) < WEAK
            )
            stats.append(
                KanjiStat(
                    kanji=char,
                    answers=answers,
                    accuracy=accuracy,
                    blamed=sum(r.blamed for r in rows),
                    status=_status(answers, accuracy),
                    last_at=max(r.last_at for r in rows),
                    mistakes=_ordered(by_kanji.get(char, {})),
                    students=len(rows),
                    struggling=struggling,
                    lesson=lesson_of.get(char),
                )
            )
        stats.sort(key=lambda s: (s.accuracy, -s.answers))
        return stats

    async def _words(self, params: dict) -> list[WordStat]:
        rows = await self._rows(
            f"""
            SELECT coalesce(kb_entity_id, word) AS key, max(word) AS word, max(reading) AS reading,
                   max(meaning) AS meaning, max(item) AS item, count(*) AS n, avg(credit) AS accuracy
            FROM ev WHERE {_WORDS_ONLY}
            GROUP BY 1 ORDER BY n DESC, accuracy LIMIT {MAX_WORDS}
            """,
            params,
        )
        wrong_rows = await self._rows(
            f"""
            SELECT coalesce(kb_entity_id, word) AS key, given, count(*) AS n
            FROM ev WHERE {_WORDS_ONLY} AND credit < 1 AND given <> ''
            GROUP BY 1, 2 ORDER BY n DESC, given
            """,
            params,
        )
        kinds: dict[str, dict[str, int]] = defaultdict(dict)
        for row in await self._rows(
            f"""
            SELECT coalesce(kb_entity_id, word) AS key, m, count(*) AS n
            FROM ev, unnest(ev.mistakes) AS m WHERE {_WORDS_ONLY} GROUP BY 1, 2
            """,
            params,
        ):
            kinds[row.key][row.m] = row.n
        typical: dict[str, tuple[str, int]] = {}
        for row in wrong_rows:
            typical.setdefault(row.key, (row.given, row.n))
        words = []
        for row in rows:
            accuracy = float(row.accuracy)
            given, count = typical.get(row.key, (None, 0))
            words.append(
                WordStat(
                    key=row.key,
                    item=row.item,
                    word=row.word,
                    reading=row.reading,
                    meaning=row.meaning,
                    kanji=kanji_of(row.word),
                    answers=row.n,
                    accuracy=accuracy,
                    status=_status(row.n, accuracy),
                    typical_wrong=given,
                    typical_wrong_count=count,
                    mistakes=_ordered(kinds.get(row.key, {})),
                )
            )
        words.sort(key=lambda w: (w.accuracy, -w.answers))
        return words

    async def _mistakes(self, params: dict, *, test_examples: bool = True) -> list[MistakeStat]:
        counts = await self._rows(
            """
            SELECT m, count(*) AS n, count(DISTINCT user_id) AS people
            FROM ev, unnest(ev.mistakes) AS m GROUP BY m
            """,
            params,
        )
        examples = await self._rows(
            f"""
            SELECT m, word, expected, given, n FROM (
                SELECT m, word,
                       CASE WHEN mode = ANY(CAST(:meaning_modes AS text[])) THEN meaning
                            WHEN mode = ANY(CAST(:word_modes AS text[])) THEN word
                            ELSE reading END AS expected,
                       given, count(*) AS n,
                       row_number() OVER (
                           PARTITION BY m ORDER BY count(*) DESC, max(answered_at) DESC
                       ) AS rank
                FROM ev, unnest(ev.mistakes) AS m
                {'' if test_examples else 'WHERE ' + _WORDS_ONLY}
                GROUP BY m, word, expected, given
                HAVING count(*) >= {MIN_REPEATS}
            ) ranked WHERE rank <= {EXAMPLES}
            ORDER BY m, rank
            """,
            {
                **params,
                "meaning_modes": _modes_answered_with("meaning"),
                "word_modes": _modes_answered_with("word"),
            },
        )
        by_kind: dict[str, list[MistakeExample]] = defaultdict(list)
        for row in examples:
            by_kind[row.m].append(
                MistakeExample(word=row.word, expected=row.expected, given=row.given, count=row.n)
            )
        stats = [
            MistakeStat(kind=row.m, count=row.n, students=row.people, examples=by_kind.get(row.m, []))
            for row in counts
        ]
        order = {kind: index for index, kind in enumerate(MISTAKE_KINDS)}
        stats.sort(key=lambda s: (-s.count, order.get(s.kind, len(order))))
        return stats

    async def _confusions(self, params: dict) -> list[Confusion]:
        rows = await self._rows(
            f"""
            SELECT word, confused_with, mistakes[1] AS kind, max(item) AS item, count(*) AS n,
                   count(DISTINCT user_id) AS people
            FROM ev WHERE confused_with IS NOT NULL
            GROUP BY word, confused_with, mistakes[1] HAVING count(*) >= {MIN_REPEATS}
            ORDER BY n DESC, people DESC, word LIMIT {MAX_CONFUSIONS}
            """,
            params,
        )
        return [
            Confusion(
                word=row.word,
                item=row.item,
                confused_with=row.confused_with,
                kind=row.kind or "other_choice",
                count=row.n,
                students=row.people,
            )
            for row in rows
        ]

    async def _students(
        self, scope: _Scope, members: list[models.ClassroomMember], report: StatsReport
    ) -> list[StudentRow]:
        now = datetime.now(timezone.utc)
        recent = now - timedelta(days=TREND_DAYS)
        previous = now - timedelta(days=2 * TREND_DAYS)
        rows = await self._rows(
            """
            SELECT user_id,
                   count(*) FILTER (WHERE NOT aside AND answered_at >= :window) AS n,
                   avg(credit) FILTER (WHERE NOT aside AND answered_at >= :window) AS accuracy,
                   count(DISTINCT date_trunc('day', answered_at AT TIME ZONE 'UTC'))
                       FILTER (WHERE answered_at >= :window) AS days,
                   avg(credit) FILTER (WHERE NOT aside AND answered_at >= :recent) AS recent,
                   count(*) FILTER (WHERE NOT aside AND answered_at >= :recent) AS recent_n,
                   avg(credit) FILTER (WHERE NOT aside AND answered_at >= :previous AND answered_at < :recent) AS before,
                   count(*) FILTER (WHERE NOT aside AND answered_at >= :previous
                                    AND answered_at < :recent) AS before_n
            FROM every GROUP BY user_id
            """,
            {
                **scope.params(windowed=False),
                "window": scope.window_start or _EPOCH,
                "recent": recent,
                "previous": previous,
            },
        )
        weak = await self._rows(
            f"""
            SELECT user_id, count(*) AS n FROM (
                SELECT user_id, k FROM ev, unnest(ev.kanji) AS k
                WHERE {_IN_DECK}
                GROUP BY user_id, k
                HAVING count(*) >= {MIN_STUDENT_ANSWERS}
                   AND avg(CASE WHEN k = ANY(blamed) THEN credit ELSE 1 END) < {WEAK}
            ) weak GROUP BY user_id
            """,
            scope.params(),
        )
        # Not having done one kind of exercise is not having stopped.
        last_by_user = {
            row.user_id: row.last_at
            for row in await self._rows(
                "SELECT user_id, max(answered_at) AS last_at FROM every GROUP BY user_id",
                scope.unfiltered.params(windowed=False),
            )
        }
        by_user = {row.user_id: row for row in rows}
        weak_by_user = {row.user_id: row.n for row in weak}
        students = []
        for member in members:
            row = by_user.get(member.student_id)
            flags: list[str] = []
            last_at = last_by_user.get(member.student_id)
            if last_at is None or now - last_at >= timedelta(days=INACTIVE_DAYS):
                flags.append("inactive")
            accuracy = _float(row.accuracy) if row else None
            if row and row.n >= MIN_ANSWERS and accuracy is not None and accuracy < LOW_ACCURACY:
                flags.append("low")
            recent_accuracy = _float(row.recent) if row and row.recent_n >= MIN_ANSWERS else None
            before_accuracy = _float(row.before) if row and row.before_n >= MIN_ANSWERS else None
            if (
                recent_accuracy is not None
                and before_accuracy is not None
                and recent_accuracy - before_accuracy <= -DROP
            ):
                flags.append("dropping")
            students.append(
                StudentRow(
                    student_id=str(member.student_id),
                    display_name=member.student.display_name,
                    username=member.student.username,
                    joined_at=member.joined_at,
                    answers=row.n if row else 0,
                    accuracy=accuracy,
                    active_days=row.days if row else 0,
                    last_at=last_at,
                    recent_accuracy=recent_accuracy,
                    previous_accuracy=before_accuracy,
                    weak_kanji=weak_by_user.get(member.student_id, 0),
                    flags=flags,
                )
            )
        return students


# -- helpers -----------------------------------------------------------------------
def _modes_answered_with(field: str) -> list[str]:
    return [exercise.key for exercise in available_exercises() if exercise.expected_field == field]


def _lessons(part: _Part | None, kanji: list[KanjiStat]) -> list[LessonStat]:
    """A course's lessons, each with how its kanji are going."""
    if part is None:
        return []
    by_char = {stat.kanji: stat for stat in kanji}
    lessons = []
    for position, lesson in enumerate(part.deck.lessons):
        if not (part.covers(lesson.key) or any(part.covers(None, kanji) for kanji in lesson.kanji)):
            continue
        stats = [by_char[char] for char in lesson.kanji if char in by_char]
        answers = sum(s.answers for s in stats)
        lessons.append(
            LessonStat(
                key=lesson.key,
                name=lesson.name,
                names=lesson.names,
                position=position,
                kanji_count=len(lesson.kanji),
                practised=len(stats),
                answers=answers,
                accuracy=sum(s.accuracy * s.answers for s in stats) / answers if answers else None,
                weak=sum(1 for s in stats if s.status == "weak"),
            )
        )
    return lessons


def _status(answers: int, accuracy: float) -> str:
    if answers < MIN_ANSWERS:
        return "few"
    if accuracy < WEAK:
        return "weak"
    if accuracy >= STRONG:
        return "strong"
    return "learning"


def _ordered(counts: dict[str, int]) -> dict[str, int]:
    return dict(sorted(counts.items(), key=lambda item: -item[1]))


def _window(days: int | None) -> datetime | None:
    if days is None:
        return None
    if days not in ALLOWED_DAYS:
        raise StatsError(f"Choose a window of {', '.join(map(str, ALLOWED_DAYS))} days, or all time.")
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    # Today included: "7 days" is today and the six before it.
    return today - timedelta(days=days - 1)


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _float(value) -> float | None:
    return None if value is None else float(value)

