"""A class's curriculum: its teacher plans it, its students follow it."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.curriculum import (
    ClassUnit,
    Curriculum,
    Opening,
    UnitItem,
    UnitItemKind,
    current_unit,
    is_open,
    next_opening,
)
from app.models.user import User
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.classroom_repository import ClassroomRepository, as_uuid
from app.repositories.curriculum_repository import CurriculumRepository
from app.repositories.deck_repository import DeckRepository, public_id
from app.schemas.curriculum import BuildUnitsRequest, UnitInput, UnitItemInput
from app.services.curriculum_dates import move_days, on_weekdays, time_zone
from app.services.unit_progress import UnitProgress

MAX_UNITS = 200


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
    ) -> None:
        self._session = session
        self._curricula = curricula
        self._classrooms = classrooms
        self._assessments = assessments
        self._decks = decks
        self._progress = progress

    # -- reading ---------------------------------------------------------
    async def read(self, classroom_id: str, user: User) -> Curriculum:
        """Its teacher sees everything; its students a unit's title and date,
        and what is in it once it opens."""
        room = await self._classrooms.get(classroom_id)
        user_id = uuid.UUID(user.id)
        if room is None or not (
            room.teacher_id == user_id or await self._classrooms.is_member(room.id, user_id)
        ):
            raise CurriculumError("Class was not found.")
        return await self._read(room.id, user, for_teacher=room.teacher_id == user_id)

    async def _read(self, classroom_id: uuid.UUID, user: User, *, for_teacher: bool) -> Curriculum:
        now = datetime.now(timezone.utc)
        units = await self._curricula.units(classroom_id)
        at = current_unit(units, now)
        learners = await self._classrooms.student_ids(classroom_id) if for_teacher else [uuid.UUID(user.id)]
        progress = await self._progress.of([unit for unit in units if is_open(unit, now)], learners, user)

        def finished_count(unit: models.ClassUnit) -> int | None:
            parts = [progress[item.id] for item in unit.items if item.id in progress]
            return sum(all(part.finished(one) for part in parts) for one in learners) if parts else None

        def item_of(row: models.ClassUnitItem) -> UnitItem:
            part = progress.get(row.id)
            if for_teacher or part is None:
                return _item(row)
            return _item(row).model_copy(update={"done": part.done.get(learners[0], 0), "total": part.total})

        return Curriculum(
            classroom_id=str(classroom_id),
            units=[
                ClassUnit(
                    id=str(unit.id),
                    title=unit.title,
                    opening=Opening(unit.opening),
                    opens_at=unit.opens_at,
                    is_open=is_open(unit, now),
                    is_current=unit is at,
                    finished_count=finished_count(unit) if for_teacher else None,
                    items=(
                        [item_of(item) for item in unit.items] if for_teacher or is_open(unit, now) else []
                    ),
                )
                for unit in units
            ],
            next_opening_at=next_opening(units, now),
        )

    # -- the teacher's changes ---------------------------------------------
    async def add_unit(self, classroom_id: str, teacher: User, payload: UnitInput) -> Curriculum:
        room = await self._owned(classroom_id, teacher)
        await self._check_room_for(room, 1)
        [unit] = await self._curricula.add_units(room.id, [_columns(payload)])
        await self._fill(room, unit, payload.items, before=set())
        return await self._changed(room, teacher)

    async def update_unit(
        self, classroom_id: str, unit_id: str, teacher: User, payload: UnitInput
    ) -> Curriculum:
        room = await self._owned(classroom_id, teacher)
        unit = await self._unit(room, unit_id)
        await self._curricula.change_unit(unit, _columns(payload))
        before = {
            item.deck_id for other in await self._curricula.units(room.id) for item in other.items if item.deck_id
        }
        await self._fill(room, unit, payload.items, before=before)
        return await self._changed(room, teacher)

    async def delete_unit(
        self, classroom_id: str, unit_id: str, teacher: User, *, work: str | None
    ) -> Curriculum:
        """``work``: what becomes of the homework and tests in it, ``keep`` (they
        are then set like any outside the curriculum) or ``delete``."""
        room = await self._owned(classroom_id, teacher)
        await self._unit(room, unit_id)
        [unit] = [row for row in await self._curricula.units(room.id) if str(row.id) == unit_id]
        held = [item for item in unit.items if item.assignment_id or item.test_id]
        if held and work not in ("keep", "delete"):
            raise CurriculumError("Say whether to keep or delete the homework and tests in this unit.")
        if work == "delete":
            for item in held:
                await self._drop_work(room, item)
        await self._curricula.delete_unit(unit)
        return await self._changed(room, teacher)

    async def _drop_work(self, room: models.Classroom, item: models.ClassUnitItem) -> None:
        """Delete homework or a test; one that other classes have too is only
        taken off this one."""
        if item.assignment_id:
            homework = await self._assessments.get_assignment(str(item.assignment_id))
            others = [other for other in homework.classrooms if other.id != room.id]
            if others:
                await self._assessments.set_assignment_classrooms(homework, others)
            else:
                await self._assessments.delete_assignment(homework)
        else:
            test = await self._assessments.get_test(str(item.test_id))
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
        for work in await self._curricula.set_for_this_class_alone([unit.id for unit in moving]):
            if work.due_at:
                work.due_at = move_days(work.due_at, days, zone)
            if isinstance(work, models.Test) and work.available_from:
                work.available_from = move_days(work.available_from, days, zone)
        return await self._changed(room, teacher)

    async def build(self, classroom_id: str, teacher: User, payload: BuildUnitsRequest) -> Curriculum:
        """Units from a deck's lessons, a few to each, on the chosen weekdays."""
        room = await self._owned(classroom_id, teacher)
        deck = await self._deck(room.teacher_id, payload.deck_id, before=set())
        lessons = await self._decks.lessons_of(deck)
        if payload.lesson_keys:
            await self._lesson_keys(deck, payload.lesson_keys)
            lessons = [lesson for lesson in lessons if lesson.key in payload.lesson_keys]
        if not lessons:
            raise CurriculumError(f"{deck.title} has no lessons to make units from.")
        groups = [
            lessons[start : start + payload.lessons_per_unit]
            for start in range(0, len(lessons), payload.lessons_per_unit)
        ]
        await self._check_room_for(room, len(groups))
        dates: list[datetime | None] = [None] * len(groups)
        if payload.opening is Opening.at:
            dates = list(
                on_weekdays(payload.first_at, payload.weekdays, len(groups), _zone(payload.time_zone))
            )
        await self._share(room, deck)
        units = await self._curricula.add_units(
            room.id,
            [
                {
                    "title": " – ".join(dict.fromkeys([group[0].name, group[-1].name]))[:128],
                    "opening": payload.opening.value,
                    "opens_at": opens_at,
                }
                for group, opens_at in zip(groups, dates)
            ],
        )
        for unit, group in zip(units, groups):
            await self._curricula.add_item(
                unit,
                {
                    "kind": UnitItemKind.lessons.value,
                    "deck_id": deck.id,
                    "lesson_keys": [lesson.key for lesson in group],
                },
            )
        return await self._changed(room, teacher)

    # -- checks ------------------------------------------------------------
    async def _owned(self, classroom_id: str, teacher: User) -> models.Classroom:
        room = await self._classrooms.get(classroom_id)
        if room is None or str(room.teacher_id) != teacher.id:
            raise CurriculumError("Class was not found.")
        return room

    async def _unit(self, room: models.Classroom, unit_id: str) -> models.ClassUnit:
        unit = await self._curricula.get_unit(unit_id)
        if unit is None or unit.classroom_id != room.id:
            raise CurriculumError("Unit was not found.")
        return unit

    async def _check_room_for(self, room: models.Classroom, count: int) -> None:
        if len(await self._curricula.units(room.id)) + count > MAX_UNITS:
            raise CurriculumError(f"A class can have at most {MAX_UNITS} units.")

    async def _changed(self, room: models.Classroom, teacher: User) -> Curriculum:
        await self._session.flush()
        stuck = await self._curricula.never_closing(room.id)
        if stuck:
            raise CurriculumError(
                f"“{stuck[0]}” shows its answers when it closes, but has no deadline. "
                "Give it one before its unit opens, or change when it shows answers."
            )
        return await self._read(room.id, teacher, for_teacher=True)

    async def _fill(
        self, room: models.Classroom, unit: models.ClassUnit, items: list[UnitItemInput], *, before: set[uuid.UUID]
    ) -> None:
        rows: list[dict] = []
        placed: set[uuid.UUID] = set()
        for item in items:
            if item.kind is UnitItemKind.lessons:
                deck = await self._deck(room.teacher_id, item.deck_id, before=before)
                await self._share(room, deck)
                rows.append(
                    {
                        "kind": item.kind.value,
                        "deck_id": deck.id,
                        "lesson_keys": await self._lesson_keys(deck, item.lesson_keys),
                    }
                )
            elif item.kind is UnitItemKind.note:
                rows.append(
                    {"kind": item.kind.value, "title": item.title.strip(), "text": item.text.strip(), "url": item.url}
                )
            else:
                column, work = await self._work(room, item)
                if work in placed:
                    raise CurriculumError("The same homework or test is in this unit twice.")
                placed.add(work)
                rows.append({"kind": item.kind.value, column: work})
        await self._curricula.set_items(unit, rows)

    async def _work(self, room: models.Classroom, item: UnitItemInput) -> tuple[str, uuid.UUID]:
        if item.kind is UnitItemKind.homework:
            column, row = "assignment_id", await self._assessments.get_assignment(item.assignment_id or "")
        else:
            column, row = "test_id", await self._assessments.get_test(item.test_id or "")
        if row is None or all(other.id != room.id for other in row.classrooms):
            raise CurriculumError("Only homework and tests set for this class can go into its units.")
        return column, row.id

    async def _deck(self, teacher_id: uuid.UUID, deck_id: str | None, *, before: set[uuid.UUID]) -> models.Deck:
        """A course, or a deck of the teacher's own. A course no longer offered
        is refused unless the class had it already."""
        deck = await self._decks.resolve(deck_id or "")
        if deck is None or not (deck.kind is models.DeckKind.library or deck.owner_id == teacher_id):
            raise CurriculumError("A class can study courses and decks you own.")
        if deck.archived_at is not None and deck.id not in before:
            raise CurriculumError(f"{deck.title} is no longer offered.")
        return deck

    async def _share(self, room: models.Classroom, deck: models.Deck) -> None:
        if deck.kind is not models.DeckKind.library:
            await self._classrooms.share_deck(room.id, deck.id)

    async def _lesson_keys(self, deck: models.Deck, keys: list[str] | None) -> list[str] | None:
        if not keys:
            return None
        if await self._decks.unknown_lessons(deck, keys):
            raise CurriculumError(f"Some of the chosen lessons are not in {deck.title}.")
        return list(dict.fromkeys(keys))


def _zone(name: str):
    try:
        return time_zone(name)
    except ValueError as exc:
        raise CurriculumError("That time zone is not known.") from exc


def _columns(payload: UnitInput) -> dict:
    return {
        "title": payload.title.strip(),
        "opening": payload.opening.value,
        "opens_at": payload.opens_at if payload.opening is Opening.at else None,
    }


def _item(row: models.ClassUnitItem) -> UnitItem:
    base = {"id": str(row.id), "kind": UnitItemKind(row.kind)}
    if row.deck is not None:
        return UnitItem(
            **base,
            title=row.deck.title,
            titles=dict(row.deck.titles or {}),
            deck_id=public_id(row.deck),
            lesson_keys=row.lesson_keys,
            available=row.deck.archived_at is None,
        )
    if row.assignment is not None:
        return UnitItem(
            **base, title=row.assignment.title, assignment_id=str(row.assignment_id), due_at=row.assignment.due_at
        )
    if row.test is not None:
        return UnitItem(**base, title=row.test.title, test_id=str(row.test_id), due_at=row.test.due_at)
    return UnitItem(**base, title=row.title, text=row.text, url=row.url)
