"""Persistence for class curricula: units and what is in them."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import ARRAY, Select, Text, any_, delete, func, literal, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.classroom import ResultsShown
from app.models.curriculum import Opening, is_open
from app.repositories.classroom_repository import ClassroomRepository, as_uuid


class CurriculumRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def units(self, classroom_id: uuid.UUID) -> list[models.ClassUnit]:
        """In order, everything in them loaded."""
        return (await ClassroomRepository(self._session).units([classroom_id]))[classroom_id]

    # -- what learners have done -------------------------------------------
    async def words_known(self, learners: list[uuid.UUID], words: set[str]) -> dict[uuid.UUID, set[str]]:
        """Which of these words (``app.exercises.items``) each has answered right."""
        event = models.AnswerEvent
        return await self._pairs(
            select(event.user_id, event.item).where(
                event.user_id.in_(learners), event.credit >= 1, event.item == any_(literal(sorted(words), ARRAY(Text)))
            )
        )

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
            models.ClassUnit(classroom_id=classroom_id, position=first + index, items=[], **fields)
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

    async def set_items(self, unit: models.ClassUnit, items: list[dict]) -> None:
        """Replace what is in a unit, from the items' columns. Homework and
        tests another unit of the class held move here."""
        await self._session.execute(
            delete(models.ClassUnitItem).where(models.ClassUnitItem.unit_id == unit.id)
        )
        for index, fields in enumerate(items):
            await self._place(unit, index, fields)

    async def add_item(self, unit: models.ClassUnit, fields: dict) -> None:
        last = await self._session.scalar(
            select(func.max(models.ClassUnitItem.position)).where(models.ClassUnitItem.unit_id == unit.id)
        )
        await self._place(unit, 0 if last is None else last + 1, fields)

    async def _place(self, unit: models.ClassUnit, position: int, fields: dict) -> None:
        for column in (models.ClassUnitItem.assignment_id, models.ClassUnitItem.test_id):
            if fields.get(column.key):
                await self._session.execute(
                    delete(models.ClassUnitItem).where(
                        models.ClassUnitItem.classroom_id == unit.classroom_id,
                        column == fields[column.key],
                    )
                )
        self._session.add(
            models.ClassUnitItem(
                unit_id=unit.id, classroom_id=unit.classroom_id, position=position, **fields
            )
        )
        await self._session.flush()

    # -- homework and tests in units ------------------------------------------
    async def _places(
        self, work: Iterable[uuid.UUID]
    ) -> list[tuple[uuid.UUID, uuid.UUID, models.ClassUnit]]:
        """(homework or test, class, unit) for each of these in a curriculum."""
        ids = list(work)
        if not ids:
            return []
        item = models.ClassUnitItem
        placed = func.coalesce(item.assignment_id, item.test_id)
        stmt = select(placed, item.classroom_id, models.ClassUnit).join(
            models.ClassUnit, models.ClassUnit.id == item.unit_id
        ).where(placed.in_(ids))
        return [tuple(row) for row in await self._session.execute(stmt)]

    async def closed_in(
        self, work: Iterable[uuid.UUID], now: datetime
    ) -> dict[uuid.UUID, set[uuid.UUID]]:
        """The classes each homework or test has not opened in yet."""
        closed: dict[uuid.UUID, set[uuid.UUID]] = {}
        for work_id, classroom_id, unit in await self._places(work):
            if not is_open(unit, now):
                closed.setdefault(work_id, set()).add(classroom_id)
        return closed

    async def unscheduled_in(self, work_id: uuid.UUID) -> set[uuid.UUID]:
        """The classes where it waits in a unit without a date."""
        return {
            classroom_id
            for _, classroom_id, unit in await self._places([work_id])
            if unit.opening == Opening.later.value
        }

    async def keep_classes(self, work_id: uuid.UUID, classroom_ids: Iterable[uuid.UUID]) -> None:
        """Take homework or a test out of the curricula of all other classes."""
        item = models.ClassUnitItem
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
        item, test, homework = models.ClassUnitItem, models.Test, models.Assignment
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
            (models.Assignment, models.ClassUnitItem.assignment_id, models.assignment_classrooms, "assignment_id"),
            (models.Test, models.ClassUnitItem.test_id, models.test_classrooms, "test_id"),
        ):
            sole = select(links.c[key]).group_by(links.c[key]).having(func.count() == 1)
            stmt = (
                select(model)
                .join(models.ClassUnitItem, column == model.id)
                .where(models.ClassUnitItem.unit_id.in_(unit_ids), model.id.in_(sole))
            )
            found += list(await self._session.scalars(stmt))
        return found

    async def set_positions(self, ordered: list[uuid.UUID]) -> None:
        for position, unit_id in enumerate(ordered):
            await self._session.execute(
                update(models.ClassUnit).where(models.ClassUnit.id == unit_id).values(position=position)
            )
