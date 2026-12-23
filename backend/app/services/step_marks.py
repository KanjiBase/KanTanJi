"""A student saying they are done with what is only looked at."""

from __future__ import annotations

import uuid
from datetime import datetime

from app.models.user import User
from app.repositories.classroom_repository import ClassroomRepository
from app.repositories.curriculum_repository import CurriculumRepository
from app.services.unit_access import UnitAccess
from app.steps.marked import MarkedStep
from app.steps.registry import get_kind


class StepMarkError(Exception):
    pass


class StepMarks:
    def __init__(
        self, classrooms: ClassroomRepository, curricula: CurriculumRepository, access: UnitAccess
    ) -> None:
        self._classrooms = classrooms
        self._curricula = curricula
        self._access = access

    async def set(self, student: User, step_id: uuid.UUID, *, done: bool, at: datetime) -> None:
        learner = uuid.UUID(student.id)
        step = await self._curricula.step(step_id)
        if step is None or not await self._classrooms.is_member(step.classroom_id, learner):
            raise StepMarkError("That step is no longer in your class, so it was not marked.")
        if step.id not in (await self._access.of([step.classroom_id], student)).steps:
            raise StepMarkError("That step is not open to you, so it was not marked.")
        kind = get_kind(step.kind)
        if not (isinstance(kind, MarkedStep) and kind.is_marked(step)):
            raise StepMarkError("That step is not marked by hand.")
        await self._curricula.mark(step.id, learner, at if done else None)
