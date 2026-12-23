"""Persistence for teacher-written tests, homework and submissions."""

from __future__ import annotations

import uuid
from copy import deepcopy
from datetime import datetime, timezone

from sqlalchemy import delete, func, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import models
from app.db.base import Base
from app.models.classroom import (
    AcceptedAnswer,
    AnswerType,
    Assignment,
    AttemptRecord,
    AssignmentKind,
    ResultsRelease,
    SubmissionSummary,
    Test,
    TestOption,
    TestQuestion,
    TestResultSummary,
)
from app.repositories.classroom_repository import as_uuid
from app.repositories.deck_repository import public_id
from app.services.answer_release import rule_of


def _columns_of(row: Base, *, without: tuple[str, ...]) -> dict:
    """A row's own values, for a new row like it."""
    skipped = {"id", "created_at", "updated_at", *without}
    return {
        attribute.key: deepcopy(getattr(row, attribute.key))
        for attribute in inspect(type(row)).column_attrs
        if attribute.key not in skipped
    }


class AssessmentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------------
    async def get_test(self, test_id: str) -> models.Test | None:
        parsed = as_uuid(test_id)
        if parsed is None:
            return None
        stmt = (
            select(models.Test)
            .where(models.Test.id == parsed)
            .options(
                selectinload(models.Test.questions).selectinload(models.TestQuestion.options),
                selectinload(models.Test.classrooms),
            )
        )
        return await self._session.scalar(stmt)

    async def tests_for_teacher(self, teacher_id: uuid.UUID) -> list[models.Test]:
        stmt = (
            select(models.Test)
            .where(models.Test.teacher_id == teacher_id)
            .options(
                selectinload(models.Test.questions).selectinload(models.TestQuestion.options),
                selectinload(models.Test.classrooms),
            )
            .order_by(models.Test.created_at.desc())
        )
        return list(await self._session.scalars(stmt))

    async def create_test(
        self,
        *,
        teacher_id: uuid.UUID,
        title: str,
        description: str,
        available_from: datetime | None,
        due_at: datetime | None = None,
        max_attempts: int | None = None,
        results_shown: str = "on_close",
    ) -> models.Test:
        # `questions=[]` and `classrooms=[]` are set while the object is still
        # transient, which marks both collections loaded; assigning them after
        # the flush would trigger a lazy load instead.
        test = models.Test(
            teacher_id=teacher_id,
            title=title,
            description=description,
            available_from=available_from,
            due_at=due_at,
            max_attempts=max_attempts,
            results_shown=results_shown,
            questions=[],
            classrooms=[],
        )
        self._session.add(test)
        await self._session.flush()
        return test

    async def copy_test(
        self,
        test: models.Test,
        classrooms: list[models.Classroom],
        *,
        available_from: datetime | None,
        due_at: datetime | None,
    ) -> models.Test:
        """A new test with the same questions, set for these classes."""
        made = models.Test(
            **_columns_of(test, without=("available_from", "due_at")),
            available_from=available_from,
            due_at=due_at,
            classrooms=list(classrooms),
            questions=[
                models.TestQuestion(
                    **_columns_of(question, without=("test_id",)),
                    options=[
                        models.TestOption(**_columns_of(option, without=("question_id",)))
                        for option in question.options
                    ],
                )
                for question in test.questions
            ],
        )
        self._session.add(made)
        await self._session.flush()
        return made

    async def copy_assignment(
        self,
        assignment: models.Assignment,
        classrooms: list[models.Classroom],
        *,
        due_at: datetime | None,
        test_id: uuid.UUID | None,
    ) -> models.Assignment:
        """The same homework set anew for these classes, with nothing handed in."""
        fields = _columns_of(assignment, without=("due_at", "test_id"))
        return await self.create_assignment(classrooms, **fields, due_at=due_at, test_id=test_id)

    async def set_test_classrooms(
        self, test: models.Test, classrooms: list[models.Classroom]
    ) -> None:
        test.classrooms = list(classrooms)
        await self._session.flush()

    async def tests_for_classrooms(self, classroom_ids: list[uuid.UUID]) -> list[models.Test]:
        """Every test set for any of these classes."""
        if not classroom_ids:
            return []
        stmt = (
            select(models.Test)
            .join(models.test_classrooms, models.test_classrooms.c.test_id == models.Test.id)
            .where(models.test_classrooms.c.classroom_id.in_(classroom_ids))
            .options(
                selectinload(models.Test.questions).selectinload(models.TestQuestion.options),
                selectinload(models.Test.classrooms),
            )
            .order_by(models.Test.created_at.desc())
            .distinct()
        )
        return list(await self._session.scalars(stmt))

    async def record_test_submission(
        self,
        *,
        test_id: uuid.UUID,
        student_id: uuid.UUID,
        score: float,
        max_score: float,
        review: list[dict] | None = None,
    ) -> models.TestSubmission:
        row = models.TestSubmission(
            test_id=test_id,
            student_id=student_id,
            score=score,
            max_score=max_score,
            submitted_at=datetime.now(timezone.utc),
            review=review or [],
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def test_attempt_count(self, test_id: uuid.UUID, student_id: uuid.UUID) -> int:
        """How many times one student has handed in one test sat directly."""
        stmt = (
            select(func.count())
            .select_from(models.TestSubmission)
            .where(
                models.TestSubmission.test_id == test_id,
                models.TestSubmission.student_id == student_id,
            )
        )
        return int(await self._session.scalar(stmt) or 0)

    async def homework_without_deadline(self, test_id: uuid.UUID) -> list[models.Assignment]:
        """Homework setting this test with no deadline: it never closes, so
        answers shown on closing would never come out."""
        stmt = (
            select(models.Assignment)
            .where(models.Assignment.test_id == test_id, models.Assignment.due_at.is_(None))
            .options(selectinload(models.Assignment.classrooms))
            .order_by(models.Assignment.title)
        )
        return list(await self._session.scalars(stmt))

    async def own_test_submissions(
        self, test_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[models.TestSubmission]:
        """One student's attempts at one test sat directly, newest first, papers included."""
        stmt = (
            select(models.TestSubmission)
            .where(
                models.TestSubmission.test_id == test_id,
                models.TestSubmission.student_id == student_id,
            )
            .order_by(models.TestSubmission.submitted_at.desc())
        )
        return list(await self._session.scalars(stmt))

    async def own_assignment_submissions(
        self, assignment_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[models.AssignmentSubmission]:
        """One student's attempts at one piece of homework, newest first, papers included."""
        stmt = (
            select(models.AssignmentSubmission)
            .where(
                models.AssignmentSubmission.assignment_id == assignment_id,
                models.AssignmentSubmission.student_id == student_id,
            )
            .order_by(models.AssignmentSubmission.submitted_at.desc())
        )
        return list(await self._session.scalars(stmt))

    async def test_results_for(
        self, student_id: uuid.UUID, test_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, tuple[float, int]]:
        """Best score and attempt count per test, for one student."""
        if not test_ids:
            return {}
        stmt = (
            select(
                models.TestSubmission.test_id,
                func.max(models.TestSubmission.score),
                func.count(models.TestSubmission.id),
            )
            .where(
                models.TestSubmission.student_id == student_id,
                models.TestSubmission.test_id.in_(test_ids),
            )
            .group_by(models.TestSubmission.test_id)
        )
        return {
            test_id: (best, attempts)
            for test_id, best, attempts in await self._session.execute(stmt)
        }

    async def test_summaries(
        self, test_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, list[TestResultSummary]]:
        """Best attempt per student, per test — the teacher's view.

        Mirrors `summaries` for homework, minus the pass mark and lateness a
        test does not have. One query for every test the teacher owns, rather
        than one per test.
        """
        if not test_ids:
            return {}

        stmt = (
            select(models.TestSubmission)
            .where(models.TestSubmission.test_id.in_(test_ids))
            .options(selectinload(models.TestSubmission.student))
        )

        grouped: dict[uuid.UUID, dict[uuid.UUID, TestResultSummary]] = {}
        for row in await self._session.scalars(stmt):
            per_test = grouped.setdefault(row.test_id, {})
            current = per_test.get(row.student_id)
            if current is None:
                current = TestResultSummary(
                    student_id=str(row.student_id),
                    display_name=row.student.display_name,
                    max_score=row.max_score,
                )
                per_test[row.student_id] = current

            current.attempts += 1
            # The standing is the best attempt, as it is for homework: sitting
            # a paper again can only help.
            if row.score > current.best_score or current.attempts == 1:
                current.best_score = row.score
                current.max_score = row.max_score
            if current.last_submitted_at is None or row.submitted_at > current.last_submitted_at:
                current.last_submitted_at = row.submitted_at

        return {
            test_id: sorted(students.values(), key=lambda s: s.display_name.lower())
            for test_id, students in grouped.items()
        }

    async def test_submissions(self, test_id: uuid.UUID) -> list[models.TestSubmission]:
        stmt = (
            select(models.TestSubmission)
            .where(models.TestSubmission.test_id == test_id)
            .order_by(models.TestSubmission.submitted_at.desc())
        )
        return list(await self._session.scalars(stmt))

    async def test_attempts(
        self, test_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[AttemptRecord]:
        """Every time one student sat one test directly, newest first."""
        stmt = (
            select(models.TestSubmission)
            .where(
                models.TestSubmission.test_id == test_id,
                models.TestSubmission.student_id == student_id,
            )
            .order_by(models.TestSubmission.submitted_at.desc())
        )
        return [
            AttemptRecord(submitted_at=row.submitted_at, score=row.score, max_score=row.max_score)
            for row in await self._session.scalars(stmt)
        ]

    async def replace_questions(self, test: models.Test, questions: list[dict]) -> models.Test:
        """Swap the whole question set. Editing a test always rewrites it.

        Returns the test re-fetched with questions *and* their options eagerly
        loaded — a plain refresh would only load one level, leaving the options
        to lazy-load later where the async session forbids it.
        """
        await self._session.execute(
            delete(models.TestQuestion).where(models.TestQuestion.test_id == test.id)
        )
        await self._session.flush()

        for position, item in enumerate(questions):
            question = models.TestQuestion(
                test_id=test.id,
                position=position,
                answer_type=models.AnswerType(item["answer_type"]),
                prompt=item["prompt"],
                prompt_note=item.get("prompt_note", ""),
                expected_text=item.get("expected_text"),
                kana_answer=item.get("kana_answer"),
                accepted_answers=list(item.get("accepted_answers") or []),
                points=float(item.get("points", 1.0)),
            )
            self._session.add(question)
            await self._session.flush()
            for option_position, option in enumerate(item.get("options", [])):
                self._session.add(
                    models.TestOption(
                        question_id=question.id,
                        position=option_position,
                        text=option["text"],
                        is_correct=bool(option.get("is_correct", False)),
                        note=(option.get("note") or "").strip(),
                    )
                )
        await self._session.flush()
        self._session.expire(test, ["questions"])
        reloaded = await self.get_test(str(test.id))
        assert reloaded is not None  # it was just written in this transaction
        return reloaded

    async def delete_test(self, test: models.Test) -> None:
        await self._session.delete(test)
        await self._session.flush()

    @staticmethod
    def test_to_domain(
        test: models.Test,
        *,
        include_answers: bool,
        visible_classrooms: set[uuid.UUID] | None = None,
    ) -> Test:
        """``visible_classrooms`` limits the classes named to these: a student
        is told about the classes they are in, not every class it is set for."""
        questions = [
            TestQuestion(
                id=str(question.id),
                position=question.position,
                answer_type=AnswerType(question.answer_type.value),
                prompt=question.prompt,
                prompt_note=question.prompt_note,
                points=question.points,
                expected_text=question.expected_text if include_answers else None,
                kana_answer=question.kana_answer if include_answers else None,
                accepted_answers=(
                    [AcceptedAnswer(**item) for item in question.accepted_answers or []]
                    if include_answers
                    else []
                ),
                options=[
                    TestOption(
                        id=str(option.id),
                        text=option.text,
                        is_correct=option.is_correct if include_answers else None,
                        # A note says which options are wrong, so it is part of the key.
                        note=option.note if include_answers else None,
                    )
                    for option in question.options
                ],
            )
            for question in test.questions
        ]
        rooms = _named(test.classrooms, visible_classrooms)
        return Test(
            id=str(test.id),
            title=test.title,
            description=test.description,
            teacher_id=str(test.teacher_id),
            classroom_ids=[str(room.id) for room in rooms],
            classroom_names=[room.name for room in rooms],
            question_count=len(questions),
            total_points=sum(question.points for question in questions),
            questions=questions,
            available_from=test.available_from,
            due_at=test.due_at,
            max_attempts=test.max_attempts,
            results_shown=rule_of(test.results_shown),
            created_at=test.created_at,
        )

    # ------------------------------------------------------------------
    # Assignments
    # ------------------------------------------------------------------
    async def get_assignment(self, assignment_id: str) -> models.Assignment | None:
        parsed = as_uuid(assignment_id)
        if parsed is None:
            return None
        stmt = (
            select(models.Assignment)
            .where(models.Assignment.id == parsed)
            .options(
                selectinload(models.Assignment.classrooms),
                selectinload(models.Assignment.test),
            )
        )
        return await self._session.scalar(stmt)

    async def for_classrooms(self, classroom_ids: list[uuid.UUID]) -> list[models.Assignment]:
        """Homework set for any of these classes, each once."""
        if not classroom_ids:
            return []
        set_for = select(models.assignment_classrooms.c.assignment_id).where(
            models.assignment_classrooms.c.classroom_id.in_(classroom_ids)
        )
        stmt = (
            select(models.Assignment)
            .where(models.Assignment.id.in_(set_for))
            .options(
                selectinload(models.Assignment.classrooms),
                selectinload(models.Assignment.test),
            )
            .order_by(models.Assignment.due_at.nulls_last(), models.Assignment.created_at)
        )
        return list(await self._session.scalars(stmt))

    async def create_assignment(
        self, classrooms: list[models.Classroom], **fields
    ) -> models.Assignment:
        # Both collections set while transient, so neither lazy-loads later.
        assignment = models.Assignment(**fields, classrooms=list(classrooms), submissions=[])
        self._session.add(assignment)
        await self._session.flush()
        return assignment

    async def set_assignment_classrooms(
        self, assignment: models.Assignment, classrooms: list[models.Classroom]
    ) -> None:
        assignment.classrooms = list(classrooms)
        await self._session.flush()

    async def delete_assignment(self, assignment: models.Assignment) -> None:
        await self._session.delete(assignment)
        await self._session.flush()

    # ------------------------------------------------------------------
    # Submissions
    # ------------------------------------------------------------------
    async def record_submission(
        self,
        *,
        assignment_id: uuid.UUID,
        student_id: uuid.UUID,
        score: float,
        max_score: float,
        min_pass_rate: float,
        due_at: datetime | None,
        submitted_at: datetime,
        completed_offline: bool = False,
        synced_at: datetime | None = None,
        review: list[dict] | None = None,
    ) -> models.AssignmentSubmission:
        pass_rate = (score / max_score) if max_score > 0 else 0.0
        submission = models.AssignmentSubmission(
            assignment_id=assignment_id,
            student_id=student_id,
            score=score,
            max_score=max_score,
            pass_rate=pass_rate,
            passed=pass_rate >= min_pass_rate,
            # Stamped now, because the deadline may be moved afterwards.
            late=due_at is not None and submitted_at > due_at,
            submitted_at=submitted_at,
            completed_offline=completed_offline,
            synced_at=synced_at,
            review=review or [],
        )
        self._session.add(submission)
        await self._session.flush()
        return submission

    async def summaries(
        self, assignment_ids: list[uuid.UUID], *, student_id: uuid.UUID | None = None
    ) -> dict[uuid.UUID, list[SubmissionSummary]]:
        """Best attempt per student, per assignment.

        Every attempt is stored; a student's standing is their best one, so
        re-taking an assignment can only help.
        """
        if not assignment_ids:
            return {}

        stmt = (
            select(models.AssignmentSubmission)
            .where(models.AssignmentSubmission.assignment_id.in_(assignment_ids))
            .options(selectinload(models.AssignmentSubmission.student))
        )
        if student_id is not None:
            stmt = stmt.where(models.AssignmentSubmission.student_id == student_id)

        grouped: dict[uuid.UUID, dict[uuid.UUID, SubmissionSummary]] = {}
        for row in await self._session.scalars(stmt):
            per_assignment = grouped.setdefault(row.assignment_id, {})
            current = per_assignment.get(row.student_id)
            if current is None:
                current = SubmissionSummary(
                    student_id=str(row.student_id),
                    display_name=row.student.display_name,
                    max_score=row.max_score,
                )
                per_assignment[row.student_id] = current

            current.attempts += 1
            if row.pass_rate > current.best_pass_rate or current.attempts == 1:
                current.best_score = row.score
                current.max_score = row.max_score
                current.best_pass_rate = row.pass_rate
                current.passed = current.passed or row.passed
            current.passed = current.passed or row.passed
            if current.last_submitted_at is None or row.submitted_at > current.last_submitted_at:
                current.last_submitted_at = row.submitted_at
                current.late = row.late
                current.offline = row.completed_offline

        return {
            assignment_id: sorted(students.values(), key=lambda s: s.display_name.lower())
            for assignment_id, students in grouped.items()
        }

    async def attempts(
        self, assignment_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[AttemptRecord]:
        """Every attempt one student made at one piece of homework, newest first."""
        stmt = (
            select(models.AssignmentSubmission)
            .where(
                models.AssignmentSubmission.assignment_id == assignment_id,
                models.AssignmentSubmission.student_id == student_id,
            )
            .order_by(models.AssignmentSubmission.submitted_at.desc())
        )
        return [
            AttemptRecord(
                submitted_at=row.submitted_at,
                score=row.score,
                max_score=row.max_score,
                passed=row.passed,
                late=row.late,
                offline=row.completed_offline,
            )
            for row in await self._session.scalars(stmt)
        ]

    async def attempt_count(self, assignment_id: uuid.UUID, student_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(models.AssignmentSubmission)
            .where(
                models.AssignmentSubmission.assignment_id == assignment_id,
                models.AssignmentSubmission.student_id == student_id,
            )
        )
        return int(await self._session.scalar(stmt) or 0)

    # ------------------------------------------------------------------
    @staticmethod
    def assignment_to_domain(
        assignment: models.Assignment,
        *,
        deck: models.Deck | None = None,
        my_submission: SubmissionSummary | None = None,
        submissions: list[SubmissionSummary] | None = None,
        class_size: int | None = None,
        visible_classrooms: set[uuid.UUID] | None = None,
        release: ResultsRelease | None = None,
    ) -> Assignment:
        rooms = _named(assignment.classrooms, visible_classrooms)
        return Assignment(
            id=str(assignment.id),
            classroom_ids=[str(room.id) for room in rooms],
            classroom_names=[room.name for room in rooms],
            title=assignment.title,
            instructions=assignment.instructions,
            kind=AssignmentKind(assignment.kind.value),
            # The deck's *public* id — the slug for a library deck — so it is the
            # same id the deck list and the device's offline copies use.
            deck_id=public_id(deck)
            if deck is not None
            else (str(assignment.deck_id) if assignment.deck_id else None),
            deck_title=deck.title if deck is not None else None,
            deck_titles=dict(deck.titles or {}) if deck is not None else {},
            mode=assignment.mode,
            question_count=assignment.question_count,
            lesson_keys=list(assignment.lesson_keys) if assignment.lesson_keys else None,
            max_level=assignment.max_level,
            labels=list(assignment.labels) if assignment.labels else None,
            meaning_languages=list(assignment.meaning_languages) if assignment.meaning_languages else None,
            test_id=str(assignment.test_id) if assignment.test_id else None,
            test_title=assignment.test.title if assignment.test else None,
            max_attempts=assignment.test.max_attempts if assignment.test else None,
            results_shown=rule_of(assignment.test.results_shown) if assignment.test else None,
            due_at=assignment.due_at,
            min_pass_rate=assignment.min_pass_rate,
            created_at=assignment.created_at,
            my_submission=my_submission,
            release=release,
            submissions=submissions,
            class_size=class_size,
            passed_count=(
                sum(1 for item in submissions if item.passed) if submissions is not None else None
            ),
        )


def _named(
    rooms: list[models.Classroom], visible: set[uuid.UUID] | None
) -> list[models.Classroom]:
    """The classes to name, alphabetically: all of them, or those in ``visible``."""
    shown = [room for room in rooms if visible is None or room.id in visible]
    return sorted(shown, key=lambda room: room.name.lower())
