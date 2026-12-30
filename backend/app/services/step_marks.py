"""A student saying they are done with what is only looked at."""

from __future__ import annotations

import uuid
from datetime import datetime

from app.db import models
from app.models.user import User
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.classroom_repository import ClassroomRepository
from app.repositories.curriculum_repository import CurriculumRepository
from app.services.homework_results import HomeworkResults, open_parts
from app.services.unit_access import UnitAccess
from app.steps.marked import MarkedStep
from app.steps.registry import get_kind


_GONE = "That step is no longer in your class, so it was not marked."


class StepMarkError(Exception):
    pass


class StepMarks:
    def __init__(
        self,
        classrooms: ClassroomRepository,
        curricula: CurriculumRepository,
        assessments: AssessmentRepository,
        results: HomeworkResults,
        access: UnitAccess,
    ) -> None:
        self._classrooms = classrooms
        self._curricula = curricula
        self._assessments = assessments
        self._results = results
        self._access = access

    async def set(self, student: User, step_id: uuid.UUID, *, done: bool, at: datetime) -> None:
        learner = uuid.UUID(student.id)
        step = await self._curricula.step(step_id)
        if step is None:
            raise StepMarkError(_GONE)
        if not await (self._reached(step, student) if step.unit_id else self._reached_in_homework(step, student)):
            raise StepMarkError("That step is not open to you, so it was not marked.")
        kind = get_kind(step.kind)
        if not (isinstance(kind, MarkedStep) and kind.is_marked(step)):
            raise StepMarkError("That step is not marked by hand.")
        await self._curricula.mark(step.id, learner, at if done else None)

    async def _reached(self, step: models.Step, student: User) -> bool:
        if not await self._classrooms.is_member(step.classroom_id, uuid.UUID(student.id)):
            raise StepMarkError(_GONE)
        return step.id in (await self._access.of([step.classroom_id], student)).steps

    async def _reached_in_homework(self, step: models.Step, student: User) -> bool:
        homework = await self._assessments.get_assignment(str(step.homework_id))
        if homework is None or not await self._access.member_of(homework.classrooms, student):
            raise StepMarkError(_GONE)
        if not await self._access.opened_to(homework, student):
            return False
        [mine] = (await self._results.of([homework], [uuid.UUID(student.id)])).values()
        return step.id in open_parts(homework, next(iter(mine), None))
