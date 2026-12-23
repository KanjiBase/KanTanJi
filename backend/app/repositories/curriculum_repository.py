"""Persistence for class curricula: units and what is in them."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import ARRAY, Select, Text, any_, delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.classroom import ResultsShown
from app.models.curriculum import Opening
from app.repositories.classroom_repository import ClassroomRepository, as_uuid


class CurriculumRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def units(self, classroom_id: uuid.UUID) -> list[models.ClassUnit]:
        """In order, everything in them loaded."""
        return (await ClassroomRepository(self._session).units([classroom_id]))[classroom_id]

    # -- what learners have done -------------------------------------------
    async def words_known(
        self, learners: list[uuid.UUID], words: set[str]
    ) -> dict[uuid.UUID, dict[str, set[str]]]:
        """Which of these words (``app.exercises.items``) each has answered
        right, and in which exercises."""
        event = models.AnswerEvent
        rows = await self._session.execute(
            select(event.user_id, event.item, event.mode)
            .where(
                event.user_id.in_(learners), event.credit >= 1, event.item == any_(literal(sorted(words), ARRAY(Text)))
            )
            .distinct()
        )
        known: dict[uuid.UUID, dict[str, set[str]]] = {}
        for learner, word, mode in rows:
            known.setdefault(learner, {}).setdefault(word, set()).add(mode)
        return known

    async def homework_passed(
        self, learners: list[uuid.UUID], assignment_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, set[uuid.UUID]]:
        """By homework, who has passed it."""
        handed_in = models.AssignmentSubmission
        return await self._pairs(
            select(handed_in.assignment_id, handed_in.student_id).where(
                handed_in.assignment_id.in_(assignment_ids), handed_in.student_id.in_(learners), handed_in.passed
            )
        )

    async def homework_handed_in(
        self, learners: list[uuid.UUID], assignment_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, set[uuid.UUID]]:
        """By homework, who has handed it in, passed or not."""
        handed_in = models.AssignmentSubmission
        return await self._pairs(
            select(handed_in.assignment_id, handed_in.student_id).where(
                handed_in.assignment_id.in_(assignment_ids), handed_in.student_id.in_(learners)
            )
        )

    async def tests_handed_in(
        self, learners: list[uuid.UUID], test_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, set[uuid.UUID]]:
        """By test, who has handed it in."""
        handed_in = models.TestSubmission
        return await self._pairs(
            select(handed_in.test_id, handed_in.student_id).where(
                handed_in.test_id.in_(test_ids), handed_in.student_id.in_(learners)
            )
        )

    async def marked(self, learners: list[uuid.UUID], step_ids: list[uuid.UUID]) -> dict[uuid.UUID, set[uuid.UUID]]:
        """By step, who has said they are done with it."""
        mark = models.StepMark
        return await self._pairs(
            select(mark.step_id, mark.user_id).where(mark.step_id.in_(step_ids), mark.user_id.in_(learners))
        )

    async def mark(self, step_id: uuid.UUID, learner: uuid.UUID, at: datetime | None) -> None:
        """``None`` takes the mark back."""
        mark = models.StepMark
        if at is None:
            await self._session.execute(delete(mark).where(mark.step_id == step_id, mark.user_id == learner))
        else:
            await self._session.execute(
                insert(mark).values(step_id=step_id, user_id=learner, marked_at=at).on_conflict_do_nothing()
            )

    async def _pairs(self, pairs: Select) -> dict[uuid.UUID, set]:
        grouped: dict[uuid.UUID, set] = {}
        for key, value in await self._session.execute(pairs.distinct()):
            grouped.setdefault(key, set()).add(value)
        return grouped

    async def get_unit(self, unit_id: str) -> models.ClassUnit | None:
        parsed = as_uuid(unit_id)
        return await self._session.get(models.ClassUnit, parsed) if parsed else None

    async def add_units(self, classroom_id: uuid.UUID, units: list[dict]) -> list[models.ClassUnit]:
        """New units at the end, from their columns."""
        last = await self._session.scalar(
            select(func.max(models.ClassUnit.position)).where(models.ClassUnit.classroom_id == classroom_id)
        )
        first = 0 if last is None else last + 1
        rows = [
            models.ClassUnit(classroom_id=classroom_id, position=first + index, steps=[], **fields)
            for index, fields in enumerate(units)
        ]
        self._session.add_all(rows)
        await self._session.flush()
        return rows

    async def change_unit(self, unit: models.ClassUnit, fields: dict) -> None:
        for name, value in fields.items():
            setattr(unit, name, value)
        # ``units`` reads the rows again, over anything not saved by then.
        await self._session.flush()

    async def delete_unit(self, unit: models.ClassUnit) -> None:
        await self._session.execute(delete(models.ClassUnit).where(models.ClassUnit.id == unit.id))

    # -- steps -------------------------------------------------------------
    async def step(self, step_id: uuid.UUID) -> models.Step | None:
        return await self._session.get(models.Step, step_id)

    async def get_step(self, classroom_id: uuid.UUID, step_id: str) -> models.Step | None:
        parsed = as_uuid(step_id)
        step = await self._session.get(models.Step, parsed) if parsed else None
        return step if step is not None and step.classroom_id == classroom_id else None

    async def add_step(self, unit: models.ClassUnit, fields: dict) -> models.Step:
        """At the end. Homework or a test another unit of the class holds
        moves here instead, with what waits for it."""
        last = await self._session.scalar(
            select(func.max(models.Step.position)).where(models.Step.unit_id == unit.id)
        )
        step = await self._holding(unit.classroom_id, fields)
        if step is None:
            step = models.Step(classroom_id=unit.classroom_id, conditions=[])
            self._session.add(step)
        step.unit_id, step.position = unit.id, 0 if last is None else last + 1
        await self.change_step(step, fields)
        return step

    async def _holding(self, classroom_id: uuid.UUID, fields: dict) -> models.Step | None:
        for column in (models.Step.assignment_id, models.Step.test_id):
            if fields.get(column.key):
                return await self._session.scalar(
                    select(models.Step).where(
                        models.Step.classroom_id == classroom_id, column == fields[column.key]
                    )
                )
        return None

    async def count_steps(self, unit: models.ClassUnit) -> int:
        return await self._session.scalar(
            select(func.count()).select_from(models.Step).where(models.Step.unit_id == unit.id)
        )

    async def conditions_of(self, step: models.Step) -> list[dict]:
        """What it waits for, as columns for ``set_conditions``."""
        condition = models.UnlockCondition
        rows = await self._session.execute(
            select(condition.needs_unit_id, condition.needs_step_id, condition.handed_in).where(
                condition.step_id == step.id
            )
        )
        return [dict(row._mapping) for row in rows]

    async def change_step(self, step: models.Step, fields: dict) -> None:
        for name, value in fields.items():
            setattr(step, name, value)
        await self._session.flush()

    async def place_step(self, step: models.Step, unit: models.ClassUnit, position: int) -> None:
        """Into a unit, after so many of its other steps."""
        item = models.Step
        others = list(
            await self._session.scalars(
                select(item.id).where(item.unit_id == unit.id, item.id != step.id).order_by(item.position)
            )
        )
        others.insert(position, step.id)
        step.unit_id = unit.id
        await self._session.flush()
        for index, step_id in enumerate(others):
            await self._session.execute(update(item).where(item.id == step_id).values(position=index))

    async def delete_step(self, step: models.Step) -> None:
        await self._session.execute(delete(models.Step).where(models.Step.id == step.id))

    async def set_conditions(self, subject: models.ClassUnit | models.Step, conditions: list[dict]) -> None:
        """Replace what a unit or a step waits for."""
        condition = models.UnlockCondition
        own = "step_id" if isinstance(subject, models.Step) else "unit_id"
        await self._session.execute(delete(condition).where(getattr(condition, own) == subject.id))
        self._session.add_all([condition(**{own: subject.id, **fields}) for fields in conditions])
        await self._session.flush()

    # -- homework and tests in units ------------------------------------------
    async def _places(
        self, work: Iterable[uuid.UUID]
    ) -> list[tuple[uuid.UUID, uuid.UUID, models.ClassUnit]]:
        """(homework or test, class, unit) for each of these in a curriculum."""
        ids = list(work)
        if not ids:
            return []
        item = models.Step
        placed = func.coalesce(item.assignment_id, item.test_id)
        stmt = select(placed, item.classroom_id, models.ClassUnit).join(
            models.ClassUnit, models.ClassUnit.id == item.unit_id
        ).where(placed.in_(ids))
        return [tuple(row) for row in await self._session.execute(stmt)]

    async def classes_of(self, work: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        """The classes whose curriculum any of this homework and these tests is in."""
        return {classroom_id for _, classroom_id, _ in await self._places(work)}

    async def unscheduled_in(self, work_id: uuid.UUID) -> set[uuid.UUID]:
        """The classes where it waits in a unit without a date."""
        return {
            classroom_id
            for _, classroom_id, unit in await self._places([work_id])
            if unit.opening == Opening.later.value
        }

    async def keep_classes(self, work_id: uuid.UUID, classroom_ids: Iterable[uuid.UUID]) -> None:
        """Take homework or a test out of the curricula of all other classes."""
        item = models.Step
        await self._session.execute(
            delete(item).where(
                func.coalesce(item.assignment_id, item.test_id) == work_id,
                item.classroom_id.not_in(list(classroom_ids)),
            )
        )

    async def never_closing(self, classroom_id: uuid.UUID) -> list[str]:
        """Titles of the class's work that shows answers on closing but has no
        deadline, so they would never come out. One waiting in a unit without a
        date is not among them: nobody can start it yet."""
        item, test, homework = models.Step, models.Test, models.Assignment
        waiting = (
            select(func.coalesce(item.assignment_id, item.test_id))
            .join(models.ClassUnit, models.ClassUnit.id == item.unit_id)
            .where(
                item.classroom_id == classroom_id,
                models.ClassUnit.opening == Opening.later.value,
                # Lessons and notes: one NULL would make NOT IN true of nothing.
                func.coalesce(item.assignment_id, item.test_id).is_not(None),
            )
        )
        on_close = test.results_shown == ResultsShown.on_close.value
        tests = (
            select(test.title)
            .join(models.test_classrooms, models.test_classrooms.c.test_id == test.id)
            .where(
                models.test_classrooms.c.classroom_id == classroom_id,
                on_close, test.due_at.is_(None), test.id.not_in(waiting),
            )
        )
        assignments = (
            select(homework.title)
            .join(test, test.id == homework.test_id)
            .join(
                models.assignment_classrooms,
                models.assignment_classrooms.c.assignment_id == homework.id,
            )
            .where(
                models.assignment_classrooms.c.classroom_id == classroom_id,
                on_close, homework.due_at.is_(None), homework.id.not_in(waiting),
            )
        )
        return sorted([*await self._session.scalars(tests), *await self._session.scalars(assignments)])

    async def set_for_this_class_alone(self, unit_ids: list[uuid.UUID]) -> list[models.Assignment | models.Test]:
        """The homework and tests in these units that no other class has."""
        found: list[models.Assignment | models.Test] = []
        for model, column, links, key in (
            (models.Assignment, models.Step.assignment_id, models.assignment_classrooms, "assignment_id"),
            (models.Test, models.Step.test_id, models.test_classrooms, "test_id"),
        ):
            sole = select(links.c[key]).group_by(links.c[key]).having(func.count() == 1)
            stmt = (
                select(model)
                .join(models.Step, column == model.id)
                .where(models.Step.unit_id.in_(unit_ids), model.id.in_(sole))
            )
            found += list(await self._session.scalars(stmt))
        return found

    async def set_positions(self, ordered: list[uuid.UUID]) -> None:
        for position, unit_id in enumerate(ordered):
            await self._session.execute(
                update(models.ClassUnit).where(models.ClassUnit.id == unit_id).values(position=position)
            )
