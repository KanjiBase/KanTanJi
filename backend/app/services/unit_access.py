"""What of a curriculum has opened to a learner: by its dates, and by what
they have done. Worked out whenever it is asked, never stored."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timezone

from app.db import models
from app.models.curriculum import Opened, opened
from app.models.user import User
from app.repositories.classroom_repository import ClassroomRepository
from app.repositories.curriculum_repository import CurriculumRepository
from app.services.unit_progress import UnitProgress
from app.steps.base import StepProgress


def conditions_in(units: Iterable[models.ClassUnit]) -> list[models.UnlockCondition]:
    return [one for unit in units for part in (unit, *unit.steps) for one in part.conditions]


class Conditions:
    """Which conditions of these units a learner has met. What waits for a unit
    before the one they start at waits for nothing (``skipped``)."""

    def __init__(
        self,
        units: Sequence[models.ClassUnit],
        progress: dict[uuid.UUID, StepProgress],
        skipped: dict[uuid.UUID, set[uuid.UUID]] | None = None,
    ) -> None:
        self._units = {unit.id: unit for unit in units}
        self._unit_of = {step.id: unit.id for unit in units for step in unit.steps}
        self._progress = progress
        self._skipped = skipped or {}

    def skipped(self, learner: uuid.UUID) -> set[uuid.UUID]:
        return self._skipped.get(learner, set())

    def needed(self, condition: models.UnlockCondition) -> list[uuid.UUID]:
        if condition.needs_step_id:
            return [condition.needs_step_id]
        unit = self._units.get(condition.needs_unit_id)
        return [step.id for step in unit.steps] if unit else []

    def met(self, condition: models.UnlockCondition, learner: uuid.UUID) -> bool:
        """What nobody can do, such as an exercise whose deck is gone, holds nobody back."""
        unit = condition.needs_unit_id or self._unit_of.get(condition.needs_step_id)
        if unit in self.skipped(learner):
            return True
        parts = [self._progress[step] for step in self.needed(condition) if step in self._progress]
        return all(part.handed_in(learner) if condition.handed_in else part.finished(learner) for part in parts)

    def met_by(self, learner: uuid.UUID) -> Callable[[models.UnlockCondition], bool]:
        return lambda condition: self.met(condition, learner)


class UnitAccess:
    def __init__(
        self, classrooms: ClassroomRepository, curricula: CurriculumRepository, progress: UnitProgress
    ) -> None:
        self._classrooms = classrooms
        self._curricula = curricula
        self._progress = progress

    async def conditions(
        self, units: Sequence[models.ClassUnit], learners: list[uuid.UUID], viewer: User
    ) -> Conditions:
        unknown = Conditions(units, {})
        needed = {step for condition in conditions_in(units) for step in unknown.needed(condition)}
        steps = [step for unit in units for step in unit.steps if step.id in needed]
        return Conditions(
            units, await self._progress.of(steps, learners, viewer) if steps else {}, await self._skipped(units, learners)
        )

    async def _skipped(
        self, units: Sequence[models.ClassUnit], learners: list[uuid.UUID]
    ) -> dict[uuid.UUID, set[uuid.UUID]]:
        """Per learner, the units before the one they start at, of each class."""
        by_class: dict[uuid.UUID, list[models.ClassUnit]] = {}
        for unit in units:
            by_class.setdefault(unit.classroom_id, []).append(unit)
        starts = await self._classrooms.starts(list(by_class), learners) if by_class else {}
        position = {unit.id: unit.position for unit in units}
        skipped: dict[uuid.UUID, set[uuid.UUID]] = {}
        for (classroom_id, learner), start in starts.items():
            if start in position:
                skipped.setdefault(learner, set()).update(
                    unit.id for unit in by_class[classroom_id] if unit.position < position[start]
                )
        return skipped

    async def of(self, classroom_ids: Iterable[uuid.UUID], student: User) -> Opened:
        """What has opened to a student of these classes."""
        return (await self._reached(classroom_ids, student))[1]

    async def _reached(
        self, classroom_ids: Iterable[uuid.UUID], student: User
    ) -> tuple[list[models.ClassUnit], Opened]:
        by_class = await self._classrooms.units(list(classroom_ids), reread=False)
        units = [unit for of_class in by_class.values() for unit in of_class]
        learner = uuid.UUID(student.id)
        conditions = await self.conditions(units, [learner], student)
        reached = opened(units, datetime.now(timezone.utc), conditions.met_by(learner))
        reached.skipped = conditions.skipped(learner) & reached.units
        return units, reached

    async def member_of(self, rooms: Iterable[models.Classroom], user: User) -> set[uuid.UUID]:
        """Which of these classes the user is in."""
        joined = await self._classrooms.member_classroom_ids(uuid.UUID(user.id))
        return {room.id for room in rooms} & set(joined)

    async def opened_to(self, work: models.Assignment | models.Test, user: User) -> set[uuid.UUID]:
        """The user's classes in which this homework or test has opened to them:
        one whose curriculum has not reached it does not count."""
        mine = await self.member_of(work.classrooms, user)
        return mine - (await self.closed_in([work.id], user)).get(work.id, set()) if mine else mine

    async def closed_in(self, work: Iterable[uuid.UUID], student: User) -> dict[uuid.UUID, set[uuid.UUID]]:
        """The classes in which each homework or test has not opened to this student."""
        wanted = set(work)
        classroom_ids = await self._curricula.classes_of(wanted)
        if not classroom_ids:
            return {}
        units, reached = await self._reached(classroom_ids, student)
        closed: dict[uuid.UUID, set[uuid.UUID]] = {}
        for unit in units:
            for step in unit.steps:
                held = step.assignment_id or step.test_id
                if held in wanted and step.id not in reached.steps:
                    closed.setdefault(held, set()).add(unit.classroom_id)
        return closed
