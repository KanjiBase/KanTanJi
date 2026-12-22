"""Classroom and membership persistence."""

from __future__ import annotations

import secrets
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import models
from app.models.classroom import Classroom, ClassroomDetail, ClassroomMember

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

    async def member_classroom_ids(self, student_id: uuid.UUID) -> list[uuid.UUID]:
        stmt = select(models.ClassroomMember.classroom_id).where(
            models.ClassroomMember.student_id == student_id
        )
        return list(await self._session.scalars(stmt))

    # -- writing ---------------------------------------------------------
    async def create(
        self, *, teacher_id: uuid.UUID, name: str, description: str, meaning_language: str | None = None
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
            join_code=code,
            members=[],
        )
        self._session.add(classroom)
        await self._session.flush()
        return classroom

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

    async def shared_deck_ids(self, classroom_id: uuid.UUID) -> list[str]:
        links = models.deck_classrooms.c
        stmt = (
            select(models.Deck.id, models.Deck.slug)
            .join(models.deck_classrooms, links.deck_id == models.Deck.id)
            .where(links.classroom_id == classroom_id)
            .order_by(links.shared_at)
        )
        return [slug or str(deck_id) for deck_id, slug in await self._session.execute(stmt)]

    async def share_deck(self, classroom_id: uuid.UUID, deck_id: uuid.UUID) -> None:
        """Share a deck with a class too. Sharing it again changes nothing."""
        await self._session.execute(
            insert(models.deck_classrooms)
            .values(deck_id=deck_id, classroom_id=classroom_id)
            .on_conflict_do_nothing()
        )

    async def unshare_deck(self, classroom_id: uuid.UUID, deck_id: uuid.UUID) -> bool:
        """Stop sharing a deck with one class; its other classes keep it."""
        links = models.deck_classrooms.c
        result = await self._session.execute(
            delete(models.deck_classrooms).where(
                links.deck_id == deck_id, links.classroom_id == classroom_id
            )
        )
        return result.rowcount > 0

    # -- mapping ---------------------------------------------------------
    @staticmethod
    def to_domain(
        classroom: models.Classroom,
        *,
        include_code: bool,
        member_count: int = 0,
        assignment_count: int = 0,
    ) -> Classroom:
        return Classroom(
            id=str(classroom.id),
            name=classroom.name,
            description=classroom.description,
            teacher_id=str(classroom.teacher_id),
            teacher_name=classroom.teacher.display_name if classroom.teacher else "",
            # The join code is a secret: anybody holding it can enrol.
            join_code=classroom.join_code if include_code else None,
            archived=classroom.archived,
            meaning_language=classroom.meaning_language,
            member_count=member_count,
            assignment_count=assignment_count,
            created_at=classroom.created_at,
        )

    @staticmethod
    def to_detail(
        classroom: models.Classroom,
        *,
        include_code: bool,
        deck_ids: list[str],
        assignment_count: int = 0,
    ) -> ClassroomDetail:
        members = [
            ClassroomMember(
                student_id=str(member.student_id),
                username=member.student.username,
                display_name=member.student.display_name,
                joined_at=member.joined_at,
            )
            for member in sorted(classroom.members, key=lambda m: m.joined_at)
        ]
        base = ClassroomRepository.to_domain(
            classroom,
            include_code=include_code,
            member_count=len(members),
            assignment_count=assignment_count,
        )
        return ClassroomDetail(**base.model_dump(), members=members, deck_ids=deck_ids)
