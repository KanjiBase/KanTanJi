"""Persistence for teacher-written tests, homework and submissions."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from datetime import datetime, timezone

from sqlalchemy import Row, delete, func, inspect, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Load, joinedload, selectinload

from app.db import models
from app.db.base import Base
from app.models.classroom import (
    AcceptedAnswer,
    AnswerType,
    Assignment,
    AttemptRecord,
    AssignmentKind,
    PassRule,
    SubmissionSummary,
    Test,
    TestOption,
    TestQuestion,
    TestResultSummary,
    WorkPart,
)
from app.repositories.classroom_repository import as_uuid
from app.services.answer_release import rule_of
from app.steps.registry import get_kind, shown


def _columns_of(row: Base, *, without: tuple[str, ...]) -> dict:
    """A row's own values, for a new row like it."""
    skipped = {"id", "created_at", "updated_at", *without}
    return {
        attribute.key: deepcopy(getattr(row, attribute.key))
        for attribute in inspect(type(row)).column_attrs
        if attribute.key not in skipped
    }


def _parts_of(parts) -> Load:
    """The parts of homework or tests, with everything there is to show of them."""
    return selectinload(parts).options(
        joinedload(models.Step.deck),
        joinedload(models.Step.test),
        joinedload(models.Step.file),
        selectinload(models.Step.questions).selectinload(models.TestQuestion.options),
    )


def _copied_parts(parts: list[models.Step], copies: Mapping[uuid.UUID, uuid.UUID]) -> list[models.Step]:
    """``copies``: old id to new, of the tests and files that were copied too."""
    return [
        models.Step(
            kind=part.kind,
            position=part.position,
            conditions=[],
            **get_kind(part.kind).copied(part, copies),
            questions=[
                models.TestQuestion(
                    **_columns_of(question, without=("step_id",)),
                    options=[
                        models.TestOption(**_columns_of(option, without=("question_id",)))
                        for option in question.options
                    ],
                )
                for question in part.questions
            ],
        )
        for part in parts
    ]


_NOTHING_REFERRED = {"deck_id": None, "test_id": None, "file_id": None}


def _question(part: models.Step, position: int, item: dict) -> models.TestQuestion:
    return models.TestQuestion(
        step_id=part.id,
        position=position,
        answer_type=models.AnswerType(item["answer_type"]),
        prompt=item["prompt"],
        prompt_note=item.get("prompt_note", ""),
        expected_text=item.get("expected_text"),
        kana_answer=item.get("kana_answer"),
        accepted_answers=list(item.get("accepted_answers") or []),
        points=float(item.get("points", 1.0)),
        options=[
            models.TestOption(
                position=place,
                text=option["text"],
                is_correct=bool(option.get("is_correct", False)),
                note=(option.get("note") or "").strip(),
            )
            for place, option in enumerate(item.get("options", []))
        ],
    )


def _questions(part: models.Step, *, include_answers: bool) -> list[TestQuestion]:
    return [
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
                [AcceptedAnswer(**item) for item in question.accepted_answers or []] if include_answers else []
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
        for question in part.questions
    ]


def part_to_domain(part: models.Step, *, for_teacher: bool, **more) -> WorkPart:
    """Its questions are for the teacher alone; what else is known of it in ``more``."""
    kind = get_kind(part.kind)
    fields = shown(part).model_dump()
    if for_teacher:
        fields["settings"] = part.settings
    if kind.asks:
        more = {
            "questions": _questions(part, include_answers=True) if for_teacher else [],
            "question_count": len(part.questions),
            "total_points": sum(question.points for question in part.questions),
            **more,
        }
    return WorkPart(**{**fields, **more})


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
                _parts_of(models.Test.parts),
                selectinload(models.Test.classrooms),
            )
        )
        return await self._session.scalar(stmt)

    async def tests_for_teacher(self, teacher_id: uuid.UUID) -> list[models.Test]:
        stmt = (
            select(models.Test)
            .where(models.Test.teacher_id == teacher_id)
            .options(
                _parts_of(models.Test.parts),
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
        # `parts=[]` and `classrooms=[]` are set while the object is still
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
            parts=[],
            classrooms=[],
        )
        self._session.add(test)
        await self._session.flush()
        return test

    async def copy_test(
        self,
        test: models.Test,
        classrooms: list[models.Classroom],
        copies: Mapping[uuid.UUID, uuid.UUID],
        *,
        available_from: datetime | None,
        due_at: datetime | None,
    ) -> models.Test:
        """A new test with the same parts, set for these classes."""
        made = models.Test(
            **_columns_of(test, without=("available_from", "due_at")),
            available_from=available_from,
            due_at=due_at,
            classrooms=list(classrooms),
            parts=_copied_parts(test.parts, copies),
        )
        self._session.add(made)
        await self._session.flush()
        return made

    async def copy_assignment(
        self,
        assignment: models.Assignment,
        classrooms: list[models.Classroom],
        copies: Mapping[uuid.UUID, uuid.UUID],
        *,
        due_at: datetime | None,
    ) -> models.Assignment:
        """The same homework set anew for these classes, with nothing handed in."""
        fields = _columns_of(assignment, without=("due_at",))
        copy = await self.create_assignment(classrooms, **fields, due_at=due_at)
        copy.parts = _copied_parts(assignment.parts, copies)
        await self._session.flush()
        return copy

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
                _parts_of(models.Test.parts),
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

    async def tests_showing(self, file_ids: Iterable[uuid.UUID]) -> list[models.Test]:
        """Tests with any of these files in them."""
        having = select(models.Step.paper_id).where(models.Step.file_id.in_(list(file_ids)))
        stmt = (
            select(models.Test)
            .where(models.Test.id.in_(having))
            .options(_parts_of(models.Test.parts), selectinload(models.Test.classrooms))
            .order_by(models.Test.title)
        )
        return list(await self._session.scalars(stmt))

    async def homework_showing(
        self, file_ids: Iterable[uuid.UUID], test_ids: Iterable[uuid.UUID]
    ) -> list[models.Assignment]:
        """Homework with any of these files or tests in it."""
        part = models.Step
        having = select(part.homework_id).where(
            or_(part.file_id.in_(list(file_ids)), part.test_id.in_(list(test_ids)))
        )
        stmt = (
            select(models.Assignment)
            .where(models.Assignment.id.in_(having))
            .options(_parts_of(models.Assignment.parts), selectinload(models.Assignment.classrooms))
            .order_by(models.Assignment.title)
        )
        return list(await self._session.scalars(stmt))

    async def homework_without_deadline(self, test_id: uuid.UUID) -> list[models.Assignment]:
        """Homework setting this test with no deadline: it never closes, so
        answers shown on closing would never come out."""
        stmt = (
            select(models.Assignment)
            .where(
                models.Assignment.id.in_(select(models.Step.homework_id).where(models.Step.test_id == test_id)),
                models.Assignment.due_at.is_(None),
            )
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
        self, step_id: uuid.UUID, student_id: uuid.UUID
    ) -> list[models.AssignmentSubmission]:
        """One student's attempts at one part of homework, newest first, papers included."""
        stmt = (
            select(models.AssignmentSubmission)
            .where(
                models.AssignmentSubmission.step_id == step_id,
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

    async def save_parts(
        self, work: models.Test | models.Assignment, parts: list[tuple[models.Step | None, dict, list[dict] | None]]
    ) -> None:
        """Make these its parts, in this order: a part it has already (or
        ``None`` for a new one), its columns, and its questions (``None``
        leaves them as they are). Questions given are always written anew."""
        own = {"homework_id" if isinstance(work, models.Assignment) else "paper_id": work.id}
        kept = [part.id for part, _, _ in parts if part is not None]
        [column] = own
        await self._session.execute(
            delete(models.Step).where(getattr(models.Step, column) == work.id, models.Step.id.not_in(kept))
        )
        for position, (part, fields, questions) in enumerate(parts):
            if part is None:
                part = models.Step(**own)
                self._session.add(part)
            for name, value in {**_NOTHING_REFERRED, **fields, "position": position}.items():
                setattr(part, name, value)
            await self._session.flush()
            if questions is not None:
                await self._session.execute(
                    delete(models.TestQuestion).where(models.TestQuestion.step_id == part.id)
                )
                self._session.add_all([_question(part, place, item) for place, item in enumerate(questions)])
                await self._session.flush()
            # What it refers to and asks is read again.
            self._session.expire(part)
        self._session.expire(work, ["parts"])

    async def delete_test(self, test: models.Test) -> None:
        """With its steps in units; as a part of homework it stays, for what was handed in."""
        await self._session.execute(
            delete(models.Step).where(models.Step.test_id == test.id, models.Step.unit_id.is_not(None))
        )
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
            question for part in test.parts for question in _questions(part, include_answers=include_answers)
        ]
        for position, question in enumerate(questions):
            question.position = position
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
            parts=[part_to_domain(part, for_teacher=True) for part in test.parts] if include_answers else [],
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
                _parts_of(models.Assignment.parts),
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
                _parts_of(models.Assignment.parts),
            )
            .order_by(models.Assignment.due_at.nulls_last(), models.Assignment.created_at)
        )
        return list(await self._session.scalars(stmt))

    async def create_assignment(
        self, classrooms: list[models.Classroom], **fields
    ) -> models.Assignment:
        # Both collections set while transient, so neither lazy-loads later.
        assignment = models.Assignment(**fields, classrooms=list(classrooms), parts=[], submissions=[])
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
        step_id: uuid.UUID,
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
            step_id=step_id,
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

    async def attempts_at(self, step_ids: list[uuid.UUID], learners: list[uuid.UUID] | None) -> Sequence[Row]:
        """Every attempt at these parts, of everybody or of these learners, without the papers."""
        row, user = models.AssignmentSubmission, models.User
        stmt = (
            select(
                row.step_id, row.student_id, user.display_name, row.score, row.max_score, row.pass_rate, row.passed,
                row.submitted_at, row.late, row.completed_offline,
            )
            .join(user, user.id == row.student_id)
            .where(row.step_id.in_(step_ids))
            .order_by(row.submitted_at)
        )
        if learners is not None:
            stmt = stmt.where(row.student_id.in_(learners))
        return (await self._session.execute(stmt)).all() if step_ids else []

    async def marks_at(self, step_ids: list[uuid.UUID], learners: list[uuid.UUID] | None) -> Sequence[Row]:
        """Who marked these parts as done, and when."""
        mark, user = models.StepMark, models.User
        stmt = (
            select(mark.step_id, mark.user_id, user.display_name, mark.marked_at)
            .join(user, user.id == mark.user_id)
            .where(mark.step_id.in_(step_ids))
        )
        if learners is not None:
            stmt = stmt.where(mark.user_id.in_(learners))
        return (await self._session.execute(stmt)).all() if step_ids else []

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
                step_id=str(row.step_id) if row.step_id else None,
            )
            for row in await self._session.scalars(stmt)
        ]

    async def attempt_count(self, step_id: uuid.UUID, student_id: uuid.UUID) -> int:
        """At one part of homework."""
        stmt = (
            select(func.count())
            .select_from(models.AssignmentSubmission)
            .where(
                models.AssignmentSubmission.step_id == step_id,
                models.AssignmentSubmission.student_id == student_id,
            )
        )
        return int(await self._session.scalar(stmt) or 0)

    # ------------------------------------------------------------------
    @staticmethod
    def assignment_to_domain(
        assignment: models.Assignment,
        *,
        parts: list[WorkPart],
        my_submission: SubmissionSummary | None = None,
        submissions: list[SubmissionSummary] | None = None,
        class_size: int | None = None,
        visible_classrooms: set[uuid.UUID] | None = None,
    ) -> Assignment:
        rooms = _named(assignment.classrooms, visible_classrooms)
        return Assignment(
            id=str(assignment.id),
            classroom_ids=[str(room.id) for room in rooms],
            classroom_names=[room.name for room in rooms],
            title=assignment.title,
            instructions=assignment.instructions,
            parts=parts,
            pass_rule=PassRule(assignment.pass_rule),
            in_order=assignment.in_order,
            **_as_one(parts),
            due_at=assignment.due_at,
            min_pass_rate=assignment.min_pass_rate,
            created_at=assignment.created_at,
            my_submission=my_submission,
            submissions=submissions,
            class_size=class_size,
            passed_count=(
                sum(1 for item in submissions if item.passed) if submissions is not None else None
            ),
        )


def _as_one(parts: list[WorkPart]) -> dict:
    """What an app from before there were parts reads instead of them."""
    part = parts[0] if len(parts) == 1 else None
    if part is not None and part.kind == AssignmentKind.test.value:
        return {
            "kind": AssignmentKind.test,
            "test_id": part.test_id,
            "test_title": part.title or None,
            "max_attempts": part.max_attempts,
            "results_shown": part.results_shown,
            "release": part.release,
        }
    if part is not None and part.kind == "exercise":
        chosen = ("mode", "question_count", "lesson_keys", "max_level", "labels", "meaning_languages")
        return {
            "kind": AssignmentKind.deck_practice,
            "deck_id": part.deck_id,
            "deck_title": part.deck_title or None,
            "deck_titles": part.deck_titles,
            **{name: part.settings.get(name) for name in chosen},
        }
    return {"kind": AssignmentKind.set}


def _named(
    rooms: list[models.Classroom], visible: set[uuid.UUID] | None
) -> list[models.Classroom]:
    """The classes to name, alphabetically: all of them, or those in ``visible``."""
    shown = [room for room in rooms if visible is None or room.id in visible]
    return sorted(shown, key=lambda room: room.name.lower())
