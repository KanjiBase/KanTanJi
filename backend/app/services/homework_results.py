"""How students stand on homework, worked out from what they handed in.

Every attempt is kept and the best one at each part counts, so doing a part
again can only help. The homework is passed once every part is, or, if its
teacher prefers, once the average of the parts reaches the pass mark.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from app.db import models
from app.models.classroom import PartResult, PassRule, SubmissionSummary
from app.repositories.assessment_repository import AssessmentRepository
from app.steps.registry import get_kind


def counted(homework: models.Assignment) -> list[models.Step]:
    """The parts that count: those that can be done. One whose deck or test was
    deleted holds nobody back, unless nothing else is left to go by."""
    parts = [part for part in homework.parts if get_kind(part.kind).can_be_done(part)]
    return [part for part in parts if not get_kind(part.kind).gone(part)] or parts


def is_graded(part: models.Step) -> bool:
    return get_kind(part.kind).graded


def open_parts(homework: models.Assignment, standing: SubmissionSummary | None) -> set[uuid.UUID]:
    """What a student can get to: with ``in_order``, up to the first part they
    are not done with. By the average, one handed in is done."""
    if not homework.in_order:
        return {part.id for part in homework.parts}
    results = {one.step_id: one for one in standing.parts} if standing else {}
    waited_for = {part.id for part in counted(homework)}
    opened: set[uuid.UUID] = set()
    for part in homework.parts:
        opened.add(part.id)
        if part.id not in waited_for:
            continue
        result = results.get(str(part.id))
        enough = homework.pass_rule == PassRule.total.value and is_graded(part)
        if result is None or not (result.passed or (enough and result.attempts)):
            break
    return opened


@dataclass
class _Record:
    name: str
    results: dict[uuid.UUID, PartResult] = field(default_factory=dict)
    last: datetime | None = None
    late: bool = False
    offline: bool = False

    def at(self, moment: datetime, *, late: bool, offline: bool) -> None:
        if self.last is None or moment > self.last:
            self.last, self.late, self.offline = moment, late, offline


class HomeworkResults:
    def __init__(self, assessments: AssessmentRepository) -> None:
        self._assessments = assessments

    async def of(
        self, homework: Sequence[models.Assignment], learners: list[uuid.UUID] | None = None
    ) -> dict[uuid.UUID, list[SubmissionSummary]]:
        """By homework (its parts loaded), everybody who has done any of it, by
        name; or only of these learners."""
        works = {part.id: work for work in homework for part in counted(work)}
        records: dict[uuid.UUID, dict[uuid.UUID, _Record]] = {work.id: {} for work in homework}

        def of_part(step_id: uuid.UUID, student: uuid.UUID, name: str) -> tuple[_Record, PartResult]:
            record = records[works[step_id].id].setdefault(student, _Record(name))
            return record, record.results.setdefault(step_id, PartResult(step_id=str(step_id)))

        for row in await self._assessments.attempts_at(list(works), learners):
            record, result = of_part(row.step_id, row.student_id, row.display_name)
            result.attempts += 1
            if result.attempts == 1 or row.pass_rate > result.best_pass_rate:
                result.best_score, result.max_score, result.best_pass_rate = row.score, row.max_score, row.pass_rate
            result.passed = result.passed or row.passed
            record.at(row.submitted_at, late=row.late, offline=row.completed_offline)
        looked_at = [step_id for step_id, work in works.items() if not is_graded(_part(work, step_id))]
        for row in await self._assessments.marks_at(looked_at, learners):
            record, result = of_part(row.step_id, row.user_id, row.display_name)
            result.passed = True
            due = works[row.step_id].due_at
            record.at(row.marked_at, late=due is not None and row.marked_at > due, offline=False)
        return {
            work.id: sorted(
                (_summary(work, student, record) for student, record in records[work.id].items()),
                key=lambda one: one.display_name.lower(),
            )
            for work in homework
        }


def _part(work: models.Assignment, step_id: uuid.UUID) -> models.Step:
    return next(part for part in work.parts if part.id == step_id)


def _summary(work: models.Assignment, student: uuid.UUID, record: _Record) -> SubmissionSummary:
    parts = counted(work)
    nothing = PartResult(step_id="")
    results = {part.id: record.results.get(part.id, nothing) for part in parts}
    graded = [results[part.id] for part in parts if is_graded(part)]
    average = sum(one.best_pass_rate for one in graded) / len(graded) if graded else 0.0
    if work.pass_rule == PassRule.total.value and graded:
        passed = average >= work.min_pass_rate
    else:
        passed = all(one.passed for one in results.values())
    return SubmissionSummary(
        student_id=str(student),
        display_name=record.name,
        attempts=sum(one.attempts for one in graded),
        best_score=sum(one.best_score for one in graded),
        max_score=sum(one.max_score for one in graded),
        best_pass_rate=average,
        passed=passed,
        handed_in=all(one.attempts > 0 or one.passed for one in results.values()),
        last_submitted_at=record.last,
        late=record.late,
        offline=record.offline,
        parts=[one for one in results.values() if one is not nothing],
    )
