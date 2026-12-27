"""Classroom and membership persistence."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import Uuid, delete, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.db import models
from app.models.classroom import Classroom, ClassroomDetail, ClassroomMember, ClassStudy, Ordering, PublicClass
from app.models.curriculum import Opened, current_unit, merged_parts, next_opening, opened
from app.models.selection import WordSelection
from app.repositories.deck_repository import public_id

#: No O/0 or I/1 — join codes get read aloud and copied off a whiteboard.
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CODE_LENGTH = 6


def generate_join_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH))


def as_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return None


class ClassroomRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- lookup ----------------------------------------------------------
    async def get(self, classroom_id: str) -> models.Classroom | None:
        parsed = as_uuid(classroom_id)
        if parsed is None:
            return None
        stmt = (
            select(models.Classroom)
            .where(models.Classroom.id == parsed)
            .options(
                selectinload(models.Classroom.teacher),
                selectinload(models.Classroom.members).selectinload(models.ClassroomMember.student),
            )
        )
        return await self._session.scalar(stmt)

    async def get_by_join_code(self, code: str) -> models.Classroom | None:
        stmt = (
            select(models.Classroom)
            .where(func.upper(models.Classroom.join_code) == code.strip().upper())
            .options(selectinload(models.Classroom.teacher))
        )
        return await self._session.scalar(stmt)

    async def is_member(self, classroom_id: uuid.UUID, student_id: uuid.UUID) -> bool:
        stmt = select(models.ClassroomMember.student_id).where(
            models.ClassroomMember.classroom_id == classroom_id,
            models.ClassroomMember.student_id == student_id,
        )
        return await self._session.scalar(stmt) is not None

    async def for_teacher(self, teacher_id: uuid.UUID) -> list[models.Classroom]:
        stmt = (
            select(models.Classroom)
            .where(models.Classroom.teacher_id == teacher_id)
            .options(selectinload(models.Classroom.teacher))
            .order_by(models.Classroom.created_at)
        )
        return list(await self._session.scalars(stmt))

    async def for_student(self, student_id: uuid.UUID) -> list[models.Classroom]:
        stmt = (
            select(models.Classroom)
            .join(
                models.ClassroomMember,
                models.ClassroomMember.classroom_id == models.Classroom.id,
            )
            .where(models.ClassroomMember.student_id == student_id)
            .options(selectinload(models.Classroom.teacher))
            .order_by(models.Classroom.created_at)
        )
        return list(await self._session.scalars(stmt))

    async def public_for(self, deck_id: uuid.UUID) -> models.Classroom | None:
        """The public class of a course, archived or not."""
        stmt = select(models.Classroom).where(models.Classroom.public, models.Classroom.ordering_id == deck_id)
        return await self._session.scalar(stmt)

    async def public(self) -> list[models.Classroom]:
        """The public classes anyone can join, by name."""
        stmt = (
            select(models.Classroom)
            .where(models.Classroom.public, ~models.Classroom.archived)
            .options(selectinload(models.Classroom.teacher))
            .order_by(models.Classroom.name)
        )
        return list(await self._session.scalars(stmt))

    async def archive_public_without_course(self) -> list[str]:
        """Close the public classes whose course has left the library; their
        members keep them, but nobody new joins."""
        stmt = (
            select(models.Classroom)
            .outerjoin(models.Deck, models.Deck.id == models.Classroom.ordering_id)
            .where(
                models.Classroom.public,
                ~models.Classroom.archived,
                (models.Deck.id.is_(None)) | (models.Deck.archived_at.is_not(None)),
            )
        )
        closed = list(await self._session.scalars(stmt))
        for room in closed:
            room.archived = True
        await self._session.flush()
        return [room.name for room in closed]

    async def starts(
        self, classroom_ids: list[uuid.UUID], learners: list[uuid.UUID]
    ) -> dict[tuple[uuid.UUID, uuid.UUID], uuid.UUID]:
        """The unit each learner starts at, by (class, learner), where they said one."""
        members = models.ClassroomMember
        rows = await self._session.execute(
            select(members.classroom_id, members.student_id, members.start_unit_id).where(
                members.classroom_id.in_(classroom_ids),
                members.student_id.in_(learners),
                members.start_unit_id.is_not(None),
            )
        )
        return {(classroom_id, learner): start for classroom_id, learner, start in rows}

    async def set_start(self, classroom_id: uuid.UUID, student_id: uuid.UUID, unit_id: uuid.UUID | None) -> bool:
        """False when they are not in the class."""
        members = models.ClassroomMember
        member = await self._session.get(members, (classroom_id, student_id))
        if member is None:
            return False
        member.start_unit_id = unit_id
        await self._session.flush()
        return True

    async def member_classroom_ids(self, student_id: uuid.UUID) -> list[uuid.UUID]:
        stmt = select(models.ClassroomMember.classroom_id).where(
            models.ClassroomMember.student_id == student_id
        )
        return list(await self._session.scalars(stmt))

    # -- writing ---------------------------------------------------------
    async def create(
        self,
        *,
        teacher_id: uuid.UUID,
        name: str,
        description: str,
        meaning_language: str | None = None,
        ordering_id: uuid.UUID | None = None,
        first_character: str | None = None,
        last_character: str | None = None,
        public: bool = False,
    ) -> models.Classroom:
        # Codes are short, so a collision is unlikely but not impossible.
        for _ in range(10):
            code = generate_join_code()
            if await self.get_by_join_code(code) is None:
                break
        else:  # pragma: no cover - astronomically unlikely
            raise RuntimeError("Could not allocate a unique join code.")

        classroom = models.Classroom(
            teacher_id=teacher_id,
            name=name,
            description=description,
            meaning_language=meaning_language,
            ordering_id=ordering_id,
            first_character=first_character,
            last_character=last_character,
            public=public,
            join_code=code,
            members=[],
        )
        self._session.add(classroom)
        await self._session.flush()
        return classroom

    async def student_ids(self, classroom_id: uuid.UUID) -> list[uuid.UUID]:
        members = models.ClassroomMember
        return list(
            await self._session.scalars(select(members.student_id).where(members.classroom_id == classroom_id))
        )

    async def add_member(self, classroom: models.Classroom, student_id: uuid.UUID) -> bool:
        """Returns False when the student was already in the class."""
        if await self.is_member(classroom.id, student_id):
            return False
        self._session.add(
            models.ClassroomMember(classroom_id=classroom.id, student_id=student_id)
        )
        await self._session.flush()
        return True

    async def remove_member(self, classroom_id: uuid.UUID, student_id: uuid.UUID) -> bool:
        result = await self._session.execute(
            delete(models.ClassroomMember).where(
                models.ClassroomMember.classroom_id == classroom_id,
                models.ClassroomMember.student_id == student_id,
            )
        )
        await self._session.flush()
        return result.rowcount > 0

    async def delete(self, classroom: models.Classroom) -> None:
        """Delete the class, and any homework that was set for it alone.

        Homework set for other classes too stays with them; the join table's
        cascade just drops this class from it.
        """
        sole = (
            select(models.assignment_classrooms.c.assignment_id)
            .group_by(models.assignment_classrooms.c.assignment_id)
            .having(
                func.count() == 1,
                func.bool_and(models.assignment_classrooms.c.classroom_id == classroom.id),
            )
        )
        await self._session.execute(
            delete(models.Assignment).where(models.Assignment.id.in_(sole))
        )
        await self._session.delete(classroom)
        await self._session.flush()

    # -- counts ----------------------------------------------------------
    async def counts(self, classroom_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
        """(members, assignments) per classroom."""
        if not classroom_ids:
            return {}

        members = dict(
            (
                await self._session.execute(
                    select(
                        models.ClassroomMember.classroom_id,
                        func.count(models.ClassroomMember.student_id),
                    )
                    .where(models.ClassroomMember.classroom_id.in_(classroom_ids))
                    .group_by(models.ClassroomMember.classroom_id)
                )
            ).all()
        )
        assignments = dict(
            (
                await self._session.execute(
                    select(
                        models.assignment_classrooms.c.classroom_id,
                        func.count(models.assignment_classrooms.c.assignment_id),
                    )
                    .where(models.assignment_classrooms.c.classroom_id.in_(classroom_ids))
                    .group_by(models.assignment_classrooms.c.classroom_id)
                )
            ).all()
        )
        return {
            value: (members.get(value, 0), assignments.get(value, 0)) for value in classroom_ids
        }

    # -- decks: what is studied and what is shared -------------------------
    async def shared_deck_ids(self, classroom_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
        """Public ids of the decks shared with each class."""
        links = models.deck_classrooms.c
        stmt = (
            select(links.classroom_id, models.Deck.id, models.Deck.slug)
            .join(models.deck_classrooms, links.deck_id == models.Deck.id)
            .where(links.classroom_id.in_(classroom_ids))
            .order_by(links.shared_at)
        )
        shared: dict[uuid.UUID, list[str]] = {value: [] for value in classroom_ids}
        for classroom_id, deck_id, slug in await self._session.execute(stmt):
            shared[classroom_id].append(slug or str(deck_id))
        return shared

    async def units(
        self, classroom_ids: list[uuid.UUID], *, reread: bool = True
    ) -> dict[uuid.UUID, list[models.ClassUnit]]:
        """Each class's curriculum in order, everything in it loaded. Rows
        read before are read again, which drops what was loaded with them,
        such as a test's questions; ``reread=False`` leaves them be."""
        stmt = (
            select(models.ClassUnit)
            .where(models.ClassUnit.classroom_id.in_(classroom_ids))
            .options(
                selectinload(models.ClassUnit.conditions),
                selectinload(models.ClassUnit.steps).options(
                    selectinload(models.Step.conditions),
                    joinedload(models.Step.deck),
                    joinedload(models.Step.assignment).selectinload(models.Assignment.parts),
                    joinedload(models.Step.test),
                    joinedload(models.Step.file),
                )
            )
            .order_by(models.ClassUnit.position)
            .execution_options(populate_existing=reread)
        )
        units: dict[uuid.UUID, list[models.ClassUnit]] = {value: [] for value in classroom_ids}
        for unit in await self._session.scalars(stmt):
            units[unit.classroom_id].append(unit)
        return units

    async def share_deck(self, classroom_id: uuid.UUID, deck_id: uuid.UUID) -> None:
        """Share a deck with a class too. Sharing it again changes nothing."""
        await self._session.execute(
            insert(models.deck_classrooms)
            .values(deck_id=deck_id, classroom_id=classroom_id)
            .on_conflict_do_nothing()
        )

    async def copy_shared_decks(self, source_id: uuid.UUID, target_id: uuid.UUID) -> None:
        """Share with one class every deck shared with another."""
        links = models.deck_classrooms.c
        await self._session.execute(
            insert(models.deck_classrooms)
            .from_select(
                ["classroom_id", "deck_id"],
                select(literal(target_id, Uuid), links.deck_id).where(links.classroom_id == source_id),
            )
            .on_conflict_do_nothing()
        )

    async def unshare_deck(self, classroom_id: uuid.UUID, deck_id: uuid.UUID) -> bool:
        """Stop sharing a deck with one class, which takes it out of its
        curriculum too; its other classes keep it."""
        await self._session.execute(
            delete(models.Step).where(
                models.Step.deck_id == deck_id,
                models.Step.classroom_id == classroom_id,
            )
        )
        links = models.deck_classrooms.c
        result = await self._session.execute(
            delete(models.deck_classrooms).where(
                links.deck_id == deck_id, links.classroom_id == classroom_id
            )
        )
        return result.rowcount > 0

    # -- mapping ---------------------------------------------------------
    async def to_domain(
        self,
        classrooms: list[models.Classroom],
        *,
        include_code: bool,
        access: Opened | None = None,
        viewer: uuid.UUID | None = None,
    ) -> list[Classroom]:
        """``access``: the units and steps open to the student it is for;
        without it, a teacher's view, by the dates alone. ``viewer``: who that
        student is, for where they start in a public class."""
        ids = [classroom.id for classroom in classrooms]
        counts = await self.counts(ids)
        units = await self.units(ids)
        now = datetime.now(timezone.utc)
        shared = await self.shared_deck_ids(ids)
        orderings = await self.orderings(classrooms)
        public = [classroom.id for classroom in classrooms if classroom.public]
        starts = await self.starts(public, [viewer]) if viewer and public else {}
        return [
            Classroom(
                id=str(classroom.id),
                name=classroom.name,
                description=classroom.description,
                teacher_id=str(classroom.teacher_id),
                teacher_name=classroom.teacher.display_name if classroom.teacher else "",
                # The join code is a secret: anybody holding it can enrol. A
                # public class needs none.
                join_code=classroom.join_code if include_code and not classroom.public else None,
                archived=classroom.archived,
                meaning_language=classroom.meaning_language,
                ordering=orderings.get(classroom.ordering_id),
                first_character=classroom.first_character,
                last_character=classroom.last_character,
                member_count=counts[classroom.id][0],
                assignment_count=counts[classroom.id][1],
                **_progress(
                    units[classroom.id], now, access or opened(units[classroom.id], now), furthest=classroom.public
                ),
                deck_ids=shared[classroom.id],
                public=classroom.public,
                start_unit_id=str(start) if (start := starts.get((classroom.id, viewer))) else None,
                created_at=classroom.created_at,
            )
            for classroom in classrooms
        ]

    async def orderings(self, classrooms: list[models.Classroom]) -> dict[uuid.UUID, Ordering]:
        ids = {classroom.ordering_id for classroom in classrooms} - {None}
        decks = await self._session.scalars(select(models.Deck).where(models.Deck.id.in_(ids))) if ids else []
        return {
            deck.id: Ordering(deck_id=public_id(deck), title=deck.title, titles=dict(deck.titles or {}))
            for deck in decks
        }

    async def to_detail(
        self,
        classroom: models.Classroom,
        *,
        for_teacher: bool,
        access: Opened | None = None,
        viewer: uuid.UUID | None = None,
    ) -> ClassroomDetail:
        """The join code and who is in the class are for its teacher alone, and
        who is in a public class is told to nobody."""
        members = [
            ClassroomMember(
                student_id=str(member.student_id),
                username=member.student.username,
                display_name=member.student.display_name,
                joined_at=member.joined_at,
            )
            for member in sorted(classroom.members, key=lambda m: m.joined_at)
            if for_teacher and not classroom.public
        ]
        [base] = await self.to_domain([classroom], include_code=for_teacher, access=access, viewer=viewer)
        return ClassroomDetail(**base.model_dump(), members=members)


def _progress(units: list[models.ClassUnit], now: datetime, access: Opened, *, furthest: bool = False) -> dict:
    """How far a class is into its curriculum. ``furthest``: a learner is at
    the last unit open to them, as in a class without dates whose units open
    one after another; otherwise where the dates say."""
    reached = [unit for unit in units if unit.id in access.units]
    ahead = [unit for unit in reached if unit.id not in access.skipped]
    teaching = [unit for unit in ahead if _taught(unit, access)]
    if furthest:
        at, taught = (ahead or [None])[-1], (teaching or [None])[-1]
    else:
        at, taught = current_unit(reached, now), current_unit(teaching, now)
    known = [unit for unit in reached if unit.id in access.skipped]
    return {
        "studies": [*_studies(ahead, access), *_studies(known, access, before_start=True)],
        "current": _studies([taught] if taught else [], access),
        "unit_count": len(units),
        "unit_title": at.title if at else None,
        "next_opening_at": next_opening(
            [*units, *(step for unit in units for step in unit.steps)], now
        ),
    }


def _taught(unit: models.ClassUnit, access: Opened) -> list[models.Step]:
    return [step for step in unit.steps if step.deck and step.id in access.steps]


def _studies(units: list[models.ClassUnit], access: Opened, *, before_start: bool = False) -> list[ClassStudy]:
    """The decks these units teach, each once with all their parts of it."""
    parts: dict[uuid.UUID, list[models.Step]] = {}
    for unit in units:
        for step in _taught(unit, access):
            parts.setdefault(step.deck_id, []).append(step)
    studies = []
    for steps in parts.values():
        lessons, characters = merged_parts(WordSelection.model_validate(step.settings) for step in steps)
        deck = steps[0].deck
        studies.append(
            ClassStudy(
                deck_id=public_id(deck),
                title=deck.title,
                titles=dict(deck.titles or {}),
                lesson_keys=lessons,
                characters=characters,
                available=deck.archived_at is None,
                before_start=before_start,
            )
        )
    return studies
