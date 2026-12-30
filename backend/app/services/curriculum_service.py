"""A class's curriculum: its teacher plans it, its students follow it."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.exercises.registry import DEFAULT_MODE
from app.models.classroom import ResultsShown
from app.models.curriculum import (
    ClassUnit,
    Condition,
    Curriculum,
    Opening,
    Step,
    current_unit,
    is_open,
    next_opening,
    opened,
)
from app.models.deck import Deck
from app.models.user import User
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.class_file_repository import ClassFileRepository
from app.repositories.classroom_repository import ClassroomRepository, as_uuid
from app.repositories.curriculum_repository import CurriculumRepository
from app.repositories.deck_repository import DeckRepository
from app.schemas.classroom import OrderingInput, PartInput
from app.schemas.curriculum import (
    ConditionInput,
    NewUnit,
    PlaceStepRequest,
    PlannedClassUnit,
    PlanPreview,
    PlanRequest,
    StepInput,
    UnitInput,
)
from app.services.assessment_error import AssessmentError
from app.services.class_plan import PlanError, PlannedUnit, characters_between, planned_units, unplanned
from app.services.curator import acts_for
from app.services.curriculum_dates import move_days, time_zone
from app.services.unit_access import UnitAccess
from app.services.test_questions import MAX_QUESTIONS
from app.services.unit_progress import UnitProgress
from app.services.work_parts import WorkParts
from app.steps.base import Place, StepError, StepProgress
from app.steps.registry import get_kind, title_of
from app.steps.registry import shown as step_shown

MAX_UNITS = 200
#: To a unit.
MAX_STEPS = 50
#: Of a test made with the plan, about.
TEST_QUESTIONS = 20


class CurriculumError(Exception):
    """A change to a curriculum that cannot be made."""


class CurriculumService:
    def __init__(
        self,
        session: AsyncSession,
        curricula: CurriculumRepository,
        classrooms: ClassroomRepository,
        assessments: AssessmentRepository,
        decks: DeckRepository,
        progress: UnitProgress,
        access: UnitAccess,
        files: ClassFileRepository,
        parts: WorkParts,
    ) -> None:
        self._session = session
        self._curricula = curricula
        self._classrooms = classrooms
        self._assessments = assessments
        self._decks = decks
        self._progress = progress
        self._access = access
        self._files = files
        self._parts = parts

    # -- reading ---------------------------------------------------------
    async def read(self, classroom_id: str, user: User) -> Curriculum:
        """Its teacher sees everything; its students a unit's title and date,
        and what is in it once it opens."""
        room = await self._classrooms.get(classroom_id)
        user_id = uuid.UUID(user.id)
        runs = room is not None and acts_for(room.teacher_id, user)
        if room is None or not (runs or await self._classrooms.is_member(room.id, user_id)):
            raise CurriculumError("Class was not found.")
        return await self._read(room.id, user, for_teacher=runs, furthest=room.public)

    async def _read(
        self, classroom_id: uuid.UUID, user: User, *, for_teacher: bool, furthest: bool = False
    ) -> Curriculum:
        """``furthest``: a student is at the last unit open to them, in a class
        whose units open one after another as each is done."""
        now = datetime.now(timezone.utc)
        units = await self._curricula.units(classroom_id)
        learners = await self._classrooms.student_ids(classroom_id) if for_teacher else [uuid.UUID(user.id)]
        dated = opened(units, now)
        progress = await self._progress.of(
            [step for unit in units if unit.id in dated.units for step in unit.steps], learners, user
        )
        conditions = await self._access.conditions(units, learners, user)
        # A teacher sees how the plan stands by its dates; whom the conditions
        # hold back differs from student to student.
        reached = dated if for_teacher else opened(units, now, conditions.met_by(learners[0]))
        open_units = [unit for unit in units if unit.id in reached.units]
        at = (open_units or [None])[-1] if furthest and not for_teacher else current_unit(open_units, now)
        by_id = {part.id: part for unit in units for part in (unit, *unit.steps)}
        gates = {one.needs_step_id for unit in units for one in unit.conditions if one.needs_step_id}
        skipped = set() if for_teacher else conditions.skipped(learners[0])

        def finished_count(unit: models.ClassUnit) -> int | None:
            parts = [progress[step.id] for step in unit.steps if step.id in progress]
            return sum(all(part.finished(one) for part in parts) for one in learners) if parts else None

        def waits(part: models.ClassUnit | models.Step, open_by_date: bool) -> dict:
            return {
                "after": [
                    _condition(
                        one,
                        by_id[one.needs_unit_id or one.needs_step_id],
                        None if for_teacher else conditions.met(one, learners[0]),
                    )
                    for one in part.conditions
                ],
                "held_count": sum(
                    not all(conditions.met(one, learner) for one in part.conditions) for learner in learners
                )
                if for_teacher and open_by_date and part.conditions
                else None,
            }

        def shown(step: models.Step) -> Step:
            waiting = {**waits(step, step.id in dated.steps), "checkpoint": step.id in gates}
            if for_teacher:
                return step_shown(step, is_open=step.id in reached.steps, **waiting)
            if step.id not in reached.steps:
                return _closed_step(step, **waiting)
            return step_shown(step, **waiting, **_done(progress.get(step.id), learners[0]))

        return Curriculum(
            classroom_id=str(classroom_id),
            units=[
                ClassUnit(
                    id=str(unit.id),
                    title=unit.title,
                    opening=Opening(unit.opening),
                    opens_at=unit.opens_at,
                    is_open=unit.id in reached.units,
                    is_current=unit is at,
                    before_start=unit.id in skipped,
                    finished_count=finished_count(unit) if for_teacher else None,
                    characters=unit.characters if for_teacher or unit.id in reached.units else None,
                    items=[shown(step) for step in unit.steps]
                    if for_teacher or unit.id in reached.units
                    else [],
                    **waits(unit, unit.id in dated.units),
                )
                for unit in units
            ],
            next_opening_at=next_opening([*units, *_dated_steps(units)], now),
            unplanned=await self._unplanned(classroom_id, units) if for_teacher else [],
        )

    async def _unplanned(self, classroom_id: uuid.UUID, units: list[models.ClassUnit]) -> list[str]:
        room = await self._classrooms.get(str(classroom_id))
        ordering = await self._session.get(models.Deck, room.ordering_id) if room.ordering_id else None
        if ordering is None:
            return []
        deck = await self._decks.load(ordering)
        return unplanned(deck, room.first_character, room.last_character, units)

    # -- the teacher's changes ---------------------------------------------
    async def add_unit(self, classroom_id: str, teacher: User, payload: NewUnit) -> Curriculum:
        room = await self._owned(classroom_id, teacher)
        await self._check_room_for(room, 1)
        [unit] = await self._curricula.add_units(room.id, [_columns(payload)])
        await self._wait_for(room, unit, payload.after)
        for item in payload.items:
            await self._add_step(room, unit, item)
        return await self._changed(room, teacher)

    async def update_unit(
        self, classroom_id: str, unit_id: str, teacher: User, payload: UnitInput
    ) -> Curriculum:
        room = await self._owned(classroom_id, teacher)
        unit = await self._unit(room, unit_id)
        await self._curricula.change_unit(unit, _columns(payload))
        await self._wait_for(room, unit, payload.after)
        return await self._changed(room, teacher)

    async def delete_unit(
        self, classroom_id: str, unit_id: str, teacher: User, *, work: str | None
    ) -> Curriculum:
        """``work``: what becomes of the homework and tests in it, ``keep`` (they
        are then set like any outside the curriculum) or ``delete``."""
        room = await self._owned(classroom_id, teacher)
        await self._unit(room, unit_id)
        [unit] = [row for row in await self._curricula.units(room.id) if str(row.id) == unit_id]
        held = [step for step in unit.steps if step.assignment_id or step.test_id]
        if held and work not in ("keep", "delete"):
            raise CurriculumError("Say whether to keep or delete the homework and tests in this unit.")
        if work == "delete":
            for step in held:
                await self._drop_work(room, step)
        await self._curricula.delete_unit(unit)
        return await self._changed(room, teacher)

    # -- its steps -----------------------------------------------------------
    async def add_step(
        self, classroom_id: str, unit_id: str, teacher: User, payload: StepInput
    ) -> Curriculum:
        room = await self._owned(classroom_id, teacher)
        await self._add_step(room, await self._unit(room, unit_id), payload)
        return await self._changed(room, teacher)

    async def change_step(
        self, classroom_id: str, step_id: str, teacher: User, payload: StepInput
    ) -> Curriculum:
        room = await self._owned(classroom_id, teacher)
        step = await self._step(room, step_id)
        if payload.kind != step.kind:
            raise CurriculumError("A step cannot turn into another kind.")
        # Changed by hand, it is no longer the sync's to make again.
        await self._curricula.change_step(
            step, {**await self._checked(room, payload, keeps=step.deck_id), "generated": False}
        )
        await self._wait_for(room, step, payload.after)
        return await self._changed(room, teacher)

    async def place_step(
        self, classroom_id: str, step_id: str, teacher: User, payload: PlaceStepRequest
    ) -> Curriculum:
        room = await self._owned(classroom_id, teacher)
        await self._curricula.place_step(
            await self._step(room, step_id), await self._unit(room, payload.unit_id), payload.position
        )
        return await self._changed(room, teacher)

    async def duplicate_step(self, classroom_id: str, step_id: str, teacher: User) -> Curriculum:
        """A second one right after it, that waits for the same."""
        room = await self._owned(classroom_id, teacher)
        step = await self._step(room, step_id)
        unit = await self._curricula.get_unit(str(step.unit_id))
        await self._check_steps_of(unit)
        position, waits = step.position, await self._curricula.conditions_of(step)
        columns = await get_kind(step.kind).duplicated(step, self._place(room))
        copy = await self._curricula.add_step(
            unit, {"kind": step.kind, "opens_at": step.opens_at, **columns}
        )
        await self._curricula.set_conditions(copy, waits)
        await self._curricula.place_step(copy, unit, position + 1)
        return await self._changed(room, teacher)

    async def delete_step(
        self, classroom_id: str, step_id: str, teacher: User, *, work: str | None
    ) -> Curriculum:
        """``work`` as for a unit, for homework and tests."""
        room = await self._owned(classroom_id, teacher)
        step = await self._step(room, step_id)
        if (step.assignment_id or step.test_id) and work not in ("keep", "delete"):
            raise CurriculumError("Say whether to keep or delete the homework or test.")
        if work == "delete" and (step.assignment_id or step.test_id):
            await self._drop_work(room, step)
        await self._curricula.delete_step(step)
        return await self._changed(room, teacher)

    async def _drop_work(self, room: models.Classroom, step: models.Step) -> None:
        """Delete homework or a test; one that other classes have too is only
        taken off this one."""
        if step.assignment_id:
            homework = await self._assessments.get_assignment(str(step.assignment_id))
            others = [other for other in homework.classrooms if other.id != room.id]
            if others:
                await self._assessments.set_assignment_classrooms(homework, others)
            else:
                await self._assessments.delete_assignment(homework)
        else:
            test = await self._assessments.get_test(str(step.test_id))
            others = [other for other in test.classrooms if other.id != room.id]
            if others:
                await self._assessments.set_test_classrooms(test, others)
            else:
                await self._assessments.delete_test(test)

    async def reorder(self, classroom_id: str, teacher: User, unit_ids: list[str]) -> Curriculum:
        room = await self._owned(classroom_id, teacher)
        ids = [as_uuid(unit_id) for unit_id in unit_ids]
        if sorted(ids, key=str) != sorted((unit.id for unit in await self._curricula.units(room.id)), key=str):
            raise CurriculumError("The units have changed since. Load the page again.")
        await self._curricula.set_positions(ids)
        return await self._changed(room, teacher)

    async def open_all(self, classroom_id: str, teacher: User) -> Curriculum:
        room = await self._owned(classroom_id, teacher)
        for unit in await self._curricula.units(room.id):
            unit.opening, unit.opens_at = Opening.now.value, None
            await self._curricula.set_conditions(unit, [])
        return await self._changed(room, teacher)

    async def move_from(
        self, classroom_id: str, unit_id: str, teacher: User, *, days: int, zone_name: str
    ) -> Curriculum:
        """Move this unit and those after it by some days, as far as they have
        not opened yet, with the dates of their homework and tests. Work other
        classes have too keeps its dates."""
        room = await self._owned(classroom_id, teacher)
        zone = _zone(zone_name)
        start = await self._unit(room, unit_id)
        now = datetime.now(timezone.utc)
        moving = [
            unit
            for unit in await self._curricula.units(room.id)
            if unit.position >= start.position and unit.opens_at and not is_open(unit, now)
        ]
        for unit in moving:
            unit.opens_at = move_days(unit.opens_at, days, zone)
        for step in _dated_steps(moving):
            step.opens_at = move_days(step.opens_at, days, zone)
        for work in await self._curricula.set_for_this_class_alone([unit.id for unit in moving]):
            if work.due_at:
                work.due_at = move_days(work.due_at, days, zone)
            if isinstance(work, models.Test) and work.available_from:
                work.available_from = move_days(work.available_from, days, zone)
        return await self._changed(room, teacher)

    # -- planning from an ordering -------------------------------------------
    async def set_ordering(self, classroom_id: str, teacher: User, given: OrderingInput) -> None:
        """Whose order of kanji the class follows, and which part of it."""
        room = await self._owned(classroom_id, teacher)
        if given.deck_id is None:
            room.ordering_id = room.first_character = room.last_character = None
            return
        row = await self._decks.resolve(given.deck_id)
        if row is None or not (row.kind is models.DeckKind.library or row.owner_id == room.teacher_id):
            raise CurriculumError("A class can follow courses and decks you own.")
        if row.archived_at is not None and row.id != room.ordering_id:
            raise CurriculumError(f"{row.title} is no longer offered.")
        self._range(await self._decks.load(row), given.first_character, given.last_character)
        room.ordering_id = row.id
        room.first_character, room.last_character = given.first_character, given.last_character

    async def preview(self, teacher: User, payload: PlanRequest, language: str | None) -> PlanPreview:
        """The units a plan would have. Nothing is written."""
        _, units = await self._planned(uuid.UUID(teacher.id), payload, language)
        return PlanPreview(
            units=[
                PlannedClassUnit(title=unit.title, characters=unit.characters, opens_at=unit.opens_at)
                for unit in units
            ]
        )

    async def build(self, classroom_id: str, teacher: User, payload: PlanRequest) -> Curriculum:
        """Units that follow a deck's order, so much of it to each, on the chosen weekdays."""
        room = await self._owned(classroom_id, teacher)
        deck, units = await self._planned(room.teacher_id, payload, room.meaning_language)
        await self._check_room_for(room, len(units))
        if any(unit.steps for unit in units):
            await self._share(room, deck)
        rows = await self._curricula.add_units(
            room.id,
            [
                {
                    "title": unit.title,
                    "characters": unit.characters or None,
                    "opening": payload.opening.value,
                    "opens_at": unit.opens_at,
                }
                for unit in units
            ],
        )
        for row, unit in zip(rows, units):
            for settings in unit.steps:
                await self._curricula.add_step(
                    row, {"kind": "exercise", "deck_id": deck.id, "settings": settings}
                )
        if payload.homework:
            await self._set_homework(room, deck, rows, units, payload.homework)
        if payload.test:
            for end in range(payload.test_every, len(units) + 1, payload.test_every):
                await self._set_test(room, deck, rows[end - 1], units[end - payload.test_every : end], payload.test)
        return await self._changed(room, teacher)

    async def _set_homework(
        self, room: models.Classroom, deck: models.Deck, rows: list[models.ClassUnit], units: list[PlannedUnit], name: str
    ) -> None:
        """Each unit's exercises once more, to pass before the next unit opens."""
        now = datetime.now(timezone.utc)
        opens = [unit.opens_at for unit in units]
        # The last one gets as long as the one before it had, or a week.
        last = opens[-1] + (opens[-1] - opens[-2] if len(opens) > 1 else timedelta(days=7)) if opens[-1] else None
        for row, unit, due_at in zip(rows, units, [*opens[1:], last]):
            if not unit.steps:
                continue
            homework = await self._assessments.create_assignment(
                [room],
                teacher_id=room.teacher_id,
                title=f"{name}: {unit.title}"[:128],
                due_at=due_at if due_at and due_at > now else None,
            )
            await self._parts.save(
                homework,
                [
                    PartInput(kind="exercise", deck_id=str(deck.id), settings=settings)
                    for settings in _with_exercise(unit.steps)
                ],
            )
            await self._curricula.add_step(row, {"kind": "homework", "assignment_id": homework.id})

    async def _set_test(
        self, room: models.Classroom, deck: models.Deck, row: models.ClassUnit, units: list[PlannedUnit], name: str
    ) -> None:
        """About these units, sat once, at the end of the last of them."""
        asked = [settings for unit in units for settings in _with_exercise(unit.steps)]
        each = max(1, TEST_QUESTIONS // max(1, len(asked)))
        questions = []
        for settings in asked:
            try:
                questions += await self._parts.draw(
                    room.teacher_id, str(deck.id), {**settings, "question_count": each}
                )
            except AssessmentError:
                continue  # Too few words to choose among: nothing to ask of that unit.
        if not questions:
            return
        test = await self._assessments.create_test(
            teacher_id=room.teacher_id,
            title=f"{name}: {units[0].title} – {units[-1].title}"[:128] if len(units) > 1 else f"{name}: {units[0].title}"[:128],
            description="",
            available_from=None,
            max_attempts=1,
            results_shown=ResultsShown.after_submit.value,
        )
        await self._assessments.set_test_classrooms(test, [room])
        await self._parts.save(test, [PartInput(kind="questions", questions=questions[:MAX_QUESTIONS])])
        await self._curricula.add_step(row, {"kind": "test", "test_id": test.id})

    async def _planned(
        self, teacher_id: uuid.UUID, payload: PlanRequest, language: str | None
    ) -> tuple[models.Deck, list[PlannedUnit]]:
        row = await self._decks.resolve(payload.deck_id)
        if row is None or not (row.kind is models.DeckKind.library or row.owner_id == teacher_id):
            raise CurriculumError("A class can follow courses and decks you own.")
        if row.archived_at is not None:
            raise CurriculumError(f"{row.title} is no longer offered.")
        try:
            units = planned_units(await self._decks.load(row), payload, _zone(payload.time_zone), language)
        except PlanError as exc:
            raise CurriculumError(str(exc)) from exc
        if len(units) > MAX_UNITS:
            raise CurriculumError(f"A class can have at most {MAX_UNITS} units.")
        return row, units

    @staticmethod
    def _range(deck: Deck, first: str | None, last: str | None) -> list[str]:
        try:
            return characters_between(deck, first, last)
        except PlanError as exc:
            raise CurriculumError(str(exc)) from exc

    # -- checks ------------------------------------------------------------
    async def _owned(self, classroom_id: str, teacher: User) -> models.Classroom:
        room = await self._classrooms.get(classroom_id)
        if room is None or not acts_for(room.teacher_id, teacher):
            raise CurriculumError("Class was not found.")
        return room

    async def _unit(self, room: models.Classroom, unit_id: str) -> models.ClassUnit:
        unit = await self._curricula.get_unit(unit_id)
        if unit is None or unit.classroom_id != room.id:
            raise CurriculumError("Unit was not found.")
        return unit

    async def _step(self, room: models.Classroom, step_id: str) -> models.Step:
        step = await self._curricula.get_step(room.id, step_id)
        if step is None:
            raise CurriculumError("Step was not found.")
        return step

    async def _check_steps_of(self, unit: models.ClassUnit) -> None:
        if await self._curricula.count_steps(unit) >= MAX_STEPS:
            raise CurriculumError(f"A unit can have at most {MAX_STEPS} steps.")

    async def _check_room_for(self, room: models.Classroom, count: int) -> None:
        if len(await self._curricula.units(room.id)) + count > MAX_UNITS:
            raise CurriculumError(f"A class can have at most {MAX_UNITS} units.")

    async def _changed(self, room: models.Classroom, teacher: User) -> Curriculum:
        await self._session.flush()
        _check_order(await self._curricula.units(room.id))
        stuck = await self._curricula.never_closing(room.id)
        if stuck:
            raise CurriculumError(
                f"“{stuck[0]}” shows its answers when it closes, but has no deadline. "
                "Give it one before its unit opens, or change when it shows answers."
            )
        return await self._read(room.id, teacher, for_teacher=True)

    def _place(self, room: models.Classroom, keeps: uuid.UUID | None = None) -> Place:
        return Place(
            room.teacher_id, [room], self._decks, self._assessments, self._files, frozenset({keeps} - {None})
        )

    async def _checked(self, room: models.Classroom, given: StepInput, *, keeps: uuid.UUID | None = None) -> dict:
        """The columns of a step, or ``CurriculumError``. A deck no longer
        offered may stay where it is (``keeps``)."""
        kind = get_kind(given.kind)
        if kind is None or "unit" not in kind.places:
            raise CurriculumError("That kind of step cannot be in a unit.")
        try:
            columns = await kind.columns(given, self._place(room, keeps))
        except StepError as exc:
            raise CurriculumError(str(exc)) from exc
        if deck_id := columns.get("deck_id"):
            await self._share(room, await self._session.get(models.Deck, deck_id))
        return {"kind": kind.key, "opens_at": given.opens_at, **columns}

    async def _add_step(self, room: models.Classroom, unit: models.ClassUnit, given: StepInput) -> None:
        await self._check_steps_of(unit)
        step = await self._curricula.add_step(unit, await self._checked(room, given))
        await self._wait_for(room, step, given.after)

    async def _wait_for(
        self, room: models.Classroom, subject: models.ClassUnit | models.Step, given: list[ConditionInput]
    ) -> None:
        rows = {}
        for one in given:
            if one.unit_id:
                needs = {"needs_unit_id": (await self._unit(room, one.unit_id)).id}
            else:
                step = await self._step(room, one.step_id)
                if not get_kind(step.kind).can_be_done(step):
                    raise CurriculumError("Nothing can wait for a step that nobody finishes.")
                needs = {"needs_step_id": step.id}
            rows[(*needs.values(),)] = {**needs, "handed_in": one.handed_in}
        await self._curricula.set_conditions(subject, list(rows.values()))

    async def _share(self, room: models.Classroom, deck: models.Deck) -> None:
        if deck.kind is not models.DeckKind.library:
            await self._classrooms.share_deck(room.id, deck.id)


def _with_exercise(steps: list[dict]) -> list[dict]:
    """In homework and tests everybody gets the same exercise, so one is chosen for them."""
    return [{**settings, "mode": settings.get("mode") or DEFAULT_MODE} for settings in steps]


def _zone(name: str):
    try:
        return time_zone(name)
    except ValueError as exc:
        raise CurriculumError("That time zone is not known.") from exc


def _columns(payload: UnitInput) -> dict:
    return {
        "title": payload.title.strip(),
        "characters": payload.characters or None,
        "opening": payload.opening.value,
        "opens_at": payload.opens_at if payload.opening is Opening.at else None,
    }


def _dated_steps(units: list[models.ClassUnit]) -> list[models.Step]:
    return [step for unit in units for step in unit.steps if step.opens_at]


def _check_order(units: list[models.ClassUnit]) -> None:
    """Only what comes earlier can be waited for, so nothing locks itself."""
    #: A unit comes before its own steps, but is not done before them.
    order: dict[uuid.UUID, tuple[int, int]] = {}
    ends: dict[uuid.UUID, tuple[int, int]] = {}
    names: dict[uuid.UUID, str] = {}
    for index, unit in enumerate(units):
        order[unit.id], ends[unit.id], names[unit.id] = (index, -1), (index, MAX_STEPS + 1), unit.title
        for place, step in enumerate(unit.steps):
            order[step.id] = ends[step.id] = (index, place)
            names[step.id] = title_of(step)
    for unit in units:
        for part in (unit, *unit.steps):
            for condition in part.conditions:
                needed = condition.needs_unit_id or condition.needs_step_id
                if ends[needed] >= order[part.id]:
                    raise CurriculumError(
                        f"“{names[part.id]}” waits for “{names[needed]}”, which has to come before it."
                    )


def _condition(
    row: models.UnlockCondition, needed: models.ClassUnit | models.Step, met: bool | None
) -> Condition:
    is_unit = row.needs_unit_id is not None
    return Condition(
        unit_id=str(needed.id) if is_unit else None,
        step_id=None if is_unit else str(needed.id),
        handed_in=row.handed_in,
        title=needed.title if is_unit else title_of(needed),
        kind=None if is_unit else needed.kind,
        met=met,
    )


def _closed_step(row: models.Step, **more) -> Step:
    """What a student may know of a step before it opens to them."""
    return Step(
        id=str(row.id), kind=row.kind, title=title_of(row), opens_at=row.opens_at, is_open=False, **more
    )


def _done(progress: StepProgress | None, learner: uuid.UUID) -> dict:
    if progress is None:
        return {}
    return {
        "done": progress.done.get(learner, 0), "total": progress.total, "left": progress.left(learner),
    }
