"""Copying a class for new students: the same curriculum on new dates."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.classroom import Classroom, ResultsShown
from app.models.curriculum import Opening
from app.models.user import User
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.class_file_repository import ClassFileRepository
from app.repositories.classroom_repository import ClassroomRepository
from app.repositories.curriculum_repository import CurriculumRepository
from app.schemas.copy_class import (
    CopiedUnit,
    CopyClassRequest,
    CopyPlan,
    CopyPreviewRequest,
    PlannedUnit,
    PlannedWork,
)
from app.steps.registry import get_kind, title_of
from app.services.curriculum_dates import CopyMode, DoesNotFit, move_days, shifts, time_zone


class CopyClassError(Exception):
    """A class that cannot be copied as asked."""


@dataclass
class _Class:
    room: models.Classroom
    units: list[models.ClassUnit]
    tests: list[models.Test]
    homework: list[models.Assignment]
    #: The unit each homework, test and dated step is in, by its id.
    placed: dict[uuid.UUID, models.ClassUnit]

    @property
    def dated_steps(self) -> list[models.Step]:
        return [step for unit in self.units for step in unit.steps if step.opens_at]


class CopyClassService:
    def __init__(
        self,
        session: AsyncSession,
        curricula: CurriculumRepository,
        classrooms: ClassroomRepository,
        assessments: AssessmentRepository,
        files: ClassFileRepository,
    ) -> None:
        self._session = session
        self._curricula = curricula
        self._classrooms = classrooms
        self._assessments = assessments
        self._files = files

    async def _load(self, classroom_id: str, teacher: User) -> _Class:
        room = await self._classrooms.get(classroom_id)
        if room is None or str(room.teacher_id) != teacher.id:
            raise CopyClassError("Class was not found.")
        units = await self._curricula.units(room.id)
        return _Class(
            room=room,
            units=units,
            # Oldest first, so the copies list in the same order.
            tests=sorted(
                await self._assessments.tests_for_classrooms([room.id]), key=lambda test: test.created_at
            ),
            homework=sorted(
                await self._assessments.for_classrooms([room.id]), key=lambda item: item.created_at
            ),
            placed={
                step.assignment_id or step.test_id: unit
                for unit in units
                for step in unit.steps
                if step.assignment_id or step.test_id
            }
            | {step.id: unit for unit in units for step in unit.steps if step.opens_at},
        )

    # -- preview -----------------------------------------------------------
    async def preview(self, classroom_id: str, teacher: User, payload: CopyPreviewRequest) -> CopyPlan:
        old = await self._load(classroom_id, teacher)
        try:
            zone = time_zone(payload.time_zone)
        except ValueError as exc:
            raise CopyClassError("That time zone is not known.") from exc
        undated = payload.mode is CopyMode.undated

        def day(moment: datetime):
            return moment.astimezone(zone).date()

        dated = sorted((unit for unit in old.units if unit.opens_at), key=lambda unit: unit.opens_at)
        # A class planned by its deadlines alone moves by the first of them.
        steps = [unit.opens_at for unit in dated] or sorted(
            moment
            for moment in [
                *(date for item in [*old.tests, *old.homework] for date in _dates(item)),
                *(step.opens_at for step in old.dated_steps),
            ]
            if moment
        )
        try:
            days = [] if undated else shifts(payload.mode, [day(at) for at in steps], payload.start, payload.end)
        except DoesNotFit as exc:
            raise CopyClassError(str(exc)) from exc
        by_unit = {unit.id: moved for unit, moved in zip(dated, days)}

        def days_for(work_id: uuid.UUID, first: datetime) -> int:
            """With its unit; outside one that has a date, with whatever came
            last before it."""
            unit = old.placed.get(work_id)
            if unit is not None and unit.id in by_unit:
                return by_unit[unit.id]
            passed = [moved for at, moved in zip(steps, days) if at <= first]
            return passed[-1] if passed else days[0]

        def planned(kind: str, item: models.Test | models.Assignment, shows_answers: list[ResultsShown]) -> PlannedWork:
            opens, due = _dates(item)
            first = opens or due
            moved = days_for(item.id, first) if first and not undated else None
            unit = old.placed.get(item.id)
            return PlannedWork(
                kind=kind,
                id=str(item.id),
                title=item.title,
                unit_id=str(unit.id) if unit else None,
                old_available_from=opens,
                old_due_at=item.due_at,
                available_from=move_days(opens, moved, zone) if opens and moved is not None else None,
                due_at=move_days(item.due_at, moved, zone) if item.due_at and moved is not None else None,
                needs_deadline=ResultsShown.on_close in shows_answers,
            )

        return CopyPlan(
            units=[
                PlannedUnit(
                    id=str(unit.id),
                    title=unit.title,
                    old_opens_at=unit.opens_at,
                    opening=Opening.later if undated else Opening(unit.opening),
                    opens_at=move_days(unit.opens_at, by_unit[unit.id], zone) if unit.id in by_unit else None,
                )
                for unit in old.units
            ],
            work=[
                *(planned("homework", item, _rules(item)) for item in old.homework),
                *(planned("test", test, [ResultsShown(test.results_shown)]) for test in old.tests),
                *(
                    PlannedWork(
                        kind="step",
                        id=str(step.id),
                        title=title_of(step),
                        unit_id=str(old.placed[step.id].id),
                        old_available_from=step.opens_at,
                        old_due_at=None,
                        available_from=None
                        if undated
                        else move_days(step.opens_at, days_for(step.id, step.opens_at), zone),
                        due_at=None,
                        needs_deadline=False,
                    )
                    for step in old.dated_steps
                ),
            ],
        )

    # -- copying -----------------------------------------------------------
    async def copy(self, classroom_id: str, teacher: User, payload: CopyClassRequest) -> Classroom:
        old = await self._load(classroom_id, teacher)
        units = {unit.id: unit for unit in payload.units}
        work = {item.id: item for item in payload.work}
        if set(units) != {str(unit.id) for unit in old.units} or set(work) != {
            str(item.id) for item in [*old.tests, *old.homework, *old.dated_steps]
        }:
            raise CopyClassError("The class has changed since. Look at the dates again.")
        for item in work.values():
            if item.available_from and item.due_at and item.due_at <= item.available_from:
                raise CopyClassError("The deadline must be after the test opens.")
        name = payload.name.strip()
        if not name:
            raise CopyClassError("Give the class a name.")

        room = await self._classrooms.create(
            teacher_id=old.room.teacher_id,
            name=name,
            description=payload.description.strip(),
            meaning_language=payload.meaning_language or old.room.meaning_language,
            ordering_id=old.room.ordering_id,
            first_character=old.room.first_character,
            last_character=old.room.last_character,
        )
        room.teacher = await self._session.get(models.User, old.room.teacher_id)
        await self._classrooms.copy_shared_decks(old.room.id, room.id)

        #: Old id to new, of files, homework and tests alike.
        copies: dict[uuid.UUID, uuid.UUID] = await self._files.copy(old.room.id, room.id)
        for test in old.tests:
            dates = work[str(test.id)]
            copied = await self._assessments.copy_test(
                test, [room], copies, available_from=dates.available_from, due_at=dates.due_at
            )
            copies[test.id] = copied.id
        for homework in old.homework:
            for part in homework.parts:
                if part.test_id and part.test_id not in copies:
                    # Set only through homework: a paper of its own, so that changing
                    # it for one class leaves the other's alone.
                    paper = await self._assessments.get_test(str(part.test_id))
                    copied = await self._assessments.copy_test(paper, [], copies, available_from=None, due_at=None)
                    copies[part.test_id] = copied.id
            copied = await self._assessments.copy_assignment(
                homework, [room], copies, due_at=work[str(homework.id)].due_at
            )
            copies[homework.id] = copied.id

        opening = {one: item.available_from for one, item in work.items()}
        await self._copy_units(old, room, units, opening, copies, payload.loose_unit_title)
        if payload.archive_old:
            old.room.archived = True
        await self._session.flush()

        stuck = await self._curricula.never_closing(room.id)
        if stuck:
            raise CopyClassError(
                f"“{stuck[0]}” shows its answers when it closes, but has no deadline. "
                "Give it one, or leave its unit without a date."
            )
        [result] = await self._classrooms.to_domain([room], include_code=True)
        return result

    async def _copy_units(
        self,
        old: _Class,
        room: models.Classroom,
        units: dict[str, CopiedUnit],
        opening: dict[str, datetime | None],
        copies: dict[uuid.UUID, uuid.UUID],
        loose_title: str | None,
    ) -> None:
        loose = [item.id for item in [*old.homework, *old.tests] if item.id not in old.placed]
        columns = [
            {
                "title": unit.title,
                "characters": unit.characters,
                "opening": units[str(unit.id)].opening.value,
                "opens_at": units[str(unit.id)].opens_at,
            }
            for unit in old.units
        ]
        rows = await self._curricula.add_units(room.id, columns)
        #: Old units and steps, by id, to their copies.
        twins: dict[uuid.UUID, models.ClassUnit | models.Step] = {}
        for unit, copy in zip(old.units, rows):
            twins[unit.id] = copy
            for step in unit.steps:
                twins[step.id] = await self._curricula.add_step(
                    copy,
                    {
                        "kind": step.kind,
                        "opens_at": opening.get(str(step.id)),
                        **get_kind(step.kind).copied(step, copies),
                    },
                )
        for unit in old.units:
            for part in (unit, *unit.steps):
                await self._curricula.set_conditions(
                    twins[part.id],
                    [
                        {
                            "needs_unit_id": one.needs_unit_id and twins[one.needs_unit_id].id,
                            "needs_step_id": one.needs_step_id and twins[one.needs_step_id].id,
                            "handed_in": one.handed_in,
                        }
                        for one in part.conditions
                    ],
                )
        if loose and loose_title:
            [waiting] = await self._curricula.add_units(
                room.id, [{"title": loose_title.strip(), "opening": Opening.later.value, "opens_at": None}]
            )
            homework = {item.id for item in old.homework}
            for one in loose:
                kind, column = ("homework", "assignment_id") if one in homework else ("test", "test_id")
                await self._curricula.add_step(waiting, {"kind": kind, column: copies[one]})


def _dates(item: models.Test | models.Assignment) -> tuple[datetime | None, datetime | None]:
    return getattr(item, "available_from", None), item.due_at


def _rules(homework: models.Assignment) -> list[ResultsShown]:
    """When the papers in it show their answers."""
    rules = [get_kind(part.kind).rules(part) for part in homework.parts]
    return [one[0] for one in rules if one is not None]
