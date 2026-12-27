"""Public classes: one for each course of the library, for anyone to join.

A public class is made from its course by the library sync, one unit to each
lesson, and made again whenever the course changes. Every unit has its
exercises and ends with a checkpoint: homework with the same exercises, which
opens the next unit to whoever passes it. There are no dates, so each learner
goes at their own pace, from the unit they start at.

What admins add to a public class is theirs (``Step.generated`` false, or a
unit without a lesson) and is kept as it is by every later sync.
"""

from __future__ import annotations

import uuid
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.classroom import PassRule
from app.models.curriculum import Opening
from app.models.deck import Deck
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.classroom_repository import ClassroomRepository
from app.repositories.curriculum_repository import CurriculumRepository
from app.repositories.deck_repository import DeckRepository
from app.repositories.user_repository import UserRepository
from app.schemas.classroom import PartInput
from app.schemas.curriculum import Pace, PlanRequest
from app.services.class_plan import PlannedUnit, planned_units
from app.services.curator import CURATOR_ID, CURATOR_NAME, CURATOR_USERNAME, NO_PASSWORD
from app.services.work_parts import WorkParts

#: What each unit practises, in this order.
EXERCISES = ("tango_to_imi", "tango_to_reading", "imi_to_tango")
#: Of those, what its checkpoint asks, so many questions of each.
CHECKPOINT_EXERCISES = ("tango_to_imi", "tango_to_reading")
CHECKPOINT_QUESTIONS = 10
#: Of the answers, how many have to be right to pass a checkpoint.
CHECKPOINT_PASS_RATE = 0.8
CHECKPOINT_TITLE = "Checkpoint"


class PublicClasses:
    def __init__(
        self,
        session: AsyncSession,
        classrooms: ClassroomRepository,
        curricula: CurriculumRepository,
        assessments: AssessmentRepository,
        decks: DeckRepository,
        parts: WorkParts,
        users: UserRepository,
    ) -> None:
        self._session = session
        self._classrooms = classrooms
        self._curricula = curricula
        self._assessments = assessments
        self._decks = decks
        self._parts = parts
        self._users = users

    @classmethod
    def of(cls, session: AsyncSession) -> PublicClasses:
        """With repositories of its own, for the library sync."""
        from app.repositories.class_file_repository import ClassFileRepository

        classrooms, decks, assessments = ClassroomRepository(session), DeckRepository(session), AssessmentRepository(session)
        parts = WorkParts(assessments, classrooms, decks, ClassFileRepository(session))
        return cls(
            session, classrooms, CurriculumRepository(session), assessments, decks, parts, UserRepository(session)
        )

    async def sync(self, deck: models.Deck) -> None:
        """Make the course's public class, or make it again as the course is now."""
        await self._users.ensure_system_user(CURATOR_ID, CURATOR_USERNAME, CURATOR_NAME, NO_PASSWORD)
        room = await self._classrooms.public_for(deck.id)
        if room is None:
            room = await self._classrooms.create(
                teacher_id=CURATOR_ID, name=deck.title[:96], description="", ordering_id=deck.id, public=True
            )
        room.name, room.archived = deck.title[:96], False

        planned = _planned(await self._decks.load(deck))
        before = await self._curricula.units(room.id)
        wanted = {key for key, _ in planned}
        for unit in before:
            if unit.lesson_key and unit.lesson_key not in wanted:
                await self._drop(unit)
        by_key = {unit.lesson_key: unit for unit in before if unit.lesson_key in wanted}

        made: list[uuid.UUID] = []
        waits_for: models.Step | None = None
        for key, unit in planned:
            row = by_key.get(key)
            if row is None:
                [row] = await self._curricula.add_units(room.id, [_columns(unit, key)])
            else:
                await self._curricula.change_unit(row, _columns(unit, key))
            await self._exercises(row, deck, unit)
            checkpoint = await self._checkpoint(room, row, deck, unit)
            await self._curricula.set_conditions(
                row, [{"needs_step_id": waits_for.id, "handed_in": False}] if waits_for else []
            )
            waits_for = checkpoint or waits_for
            made.append(row.id)
        await self._curricula.set_positions(_in_order(before, made, wanted))

    async def has_class(self, deck: models.Deck) -> bool:
        return await self._classrooms.public_for(deck.id) is not None

    async def close_gone(self) -> list[str]:
        """Archive the public classes whose course has left the library."""
        return await self._classrooms.archive_public_without_course()

    # -- the parts of a unit ------------------------------------------------
    async def _exercises(self, row: models.ClassUnit, deck: models.Deck, unit: PlannedUnit) -> None:
        """Its exercises as the course has them now; changed ones are made again."""
        made = [step for step in row.steps if step.generated and step.kind == "exercise"]
        if [step.settings for step in made] == unit.steps and all(step.deck_id == deck.id for step in made):
            return
        for step in made:
            await self._curricula.delete_step(step)
        for settings in unit.steps:
            await self._curricula.add_step(
                row, {"kind": "exercise", "deck_id": deck.id, "settings": settings, "generated": True}
            )

    async def _checkpoint(
        self, room: models.Classroom, row: models.ClassUnit, deck: models.Deck, unit: PlannedUnit
    ) -> models.Step | None:
        """The homework that ends the unit; none where there is nothing to ask."""
        asked = [
            {**settings, "question_count": CHECKPOINT_QUESTIONS}
            for settings in unit.steps
            if settings.get("mode") in CHECKPOINT_EXERCISES
        ]
        step = next((step for step in row.steps if step.generated and step.kind == "homework"), None)
        if not asked:
            if step is not None:
                await self._assessments.delete_assignment(step.assignment)
            return None
        title = f"{CHECKPOINT_TITLE}: {unit.title}"[:128]
        if step is None:
            homework = await self._assessments.create_assignment(
                [room],
                teacher_id=room.teacher_id,
                title=title,
                due_at=None,
                min_pass_rate=CHECKPOINT_PASS_RATE,
                pass_rule=PassRule.total.value,
            )
            await self._parts.save(homework, _parts(deck, asked))
            return await self._curricula.add_step(
                row, {"kind": "homework", "assignment_id": homework.id, "generated": True}
            )
        homework = await self._assessments.get_assignment(str(step.assignment_id))
        homework.title = title
        have = sorted(homework.parts, key=lambda part: part.position)
        if [part.settings for part in have] != asked:
            # The parts that stay keep what was handed in for them.
            await self._parts.save(
                homework,
                [
                    given.model_copy(update={"id": str(part.id)}) if part else given
                    for given, part in zip(_parts(deck, asked), [*have, *[None] * len(asked)])
                ],
            )
        return step

    async def _drop(self, unit: models.ClassUnit) -> None:
        """A unit whose lesson the course no longer has, with its checkpoint."""
        for step in unit.steps:
            if step.generated and step.assignment is not None:
                await self._assessments.delete_assignment(step.assignment)
        await self._curricula.delete_unit(unit)


def _planned(course: Deck) -> list[tuple[str, PlannedUnit]]:
    """A unit to each lesson of the course, with its lesson's key."""
    if not course.lessons:
        return []
    plan = PlanRequest(
        deck_id=str(course.db_id), pace=Pace.lessons, size=1, opening=Opening.now, exercises=list(EXERCISES)
    )
    units = planned_units(course, plan, ZoneInfo("UTC"), None)
    return [(lesson.key, unit) for lesson, unit in zip(course.lessons, units)]


def _columns(unit: PlannedUnit, key: str) -> dict:
    return {
        "title": unit.title,
        "characters": unit.characters or None,
        "opening": Opening.now.value,
        "opens_at": None,
        "lesson_key": key,
    }


def _parts(deck: models.Deck, asked: list[dict]) -> list[PartInput]:
    return [PartInput(kind="exercise", deck_id=str(deck.id), settings=settings) for settings in asked]


def _in_order(before: list[models.ClassUnit], made: list[uuid.UUID], wanted: set[str]) -> list[uuid.UUID]:
    """The course's units in its order, each followed by the units somebody
    added after it; those added before every lesson stay first."""
    after: dict[uuid.UUID | None, list[uuid.UUID]] = {}
    anchor: uuid.UUID | None = None
    for unit in before:
        if unit.lesson_key is None:
            after.setdefault(anchor, []).append(unit.id)
        elif unit.lesson_key in wanted:
            anchor = unit.id
    ordered = list(after.get(None, []))
    for unit_id in made:
        ordered += [unit_id, *after.get(unit_id, [])]
    return ordered
