"""Classrooms: who runs them, who is in them, and what is shared with them."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.classroom import Classroom, ClassroomDetail
from app.models.user import User
from app.repositories.classroom_repository import ClassroomRepository, as_uuid, generate_join_code
from app.repositories.deck_repository import DeckRepository

logger = logging.getLogger(__name__)

MAX_NAME_LENGTH = 96


class ClassroomError(Exception):
    """Raised when a classroom action is not allowed."""


class ClassroomService:
    def __init__(
        self,
        session: AsyncSession,
        classrooms: ClassroomRepository,
        decks: DeckRepository,
    ) -> None:
        self._session = session
        self._classrooms = classrooms
        self._decks = decks

    # -- access ----------------------------------------------------------
    async def _owned(self, classroom_id: str, teacher: User) -> models.Classroom:
        classroom = await self._classrooms.get(classroom_id)
        if classroom is None or str(classroom.teacher_id) != teacher.id:
            # Someone else's class is indistinguishable from a missing one.
            raise ClassroomError("Class was not found.")
        return classroom

    async def _visible(self, classroom_id: str, user: User) -> tuple[models.Classroom, bool]:
        """The class plus whether this user teaches it."""
        classroom = await self._classrooms.get(classroom_id)
        if classroom is None:
            raise ClassroomError("Class was not found.")
        is_teacher = str(classroom.teacher_id) == user.id
        if is_teacher:
            return classroom, True
        student_id = as_uuid(user.id)
        if student_id and await self._classrooms.is_member(classroom.id, student_id):
            return classroom, False
        raise ClassroomError("Class was not found.")

    # -- reading ---------------------------------------------------------
    async def list_for(self, user: User) -> list[Classroom]:
        user_id = as_uuid(user.id)
        if user_id is None:
            return []

        if user.can_teach:
            rows = await self._classrooms.for_teacher(user_id)
            counts = await self._classrooms.counts([row.id for row in rows])
            return [
                ClassroomRepository.to_domain(
                    row, include_code=True, member_count=counts[row.id][0],
                    assignment_count=counts[row.id][1],
                )
                for row in rows
            ]

        rows = await self._classrooms.for_student(user_id)
        counts = await self._classrooms.counts([row.id for row in rows])
        return [
            ClassroomRepository.to_domain(
                row, include_code=False, member_count=counts[row.id][0],
                assignment_count=counts[row.id][1],
            )
            for row in rows
        ]

    async def detail(self, classroom_id: str, user: User) -> ClassroomDetail:
        classroom, is_teacher = await self._visible(classroom_id, user)
        counts = await self._classrooms.counts([classroom.id])
        return ClassroomRepository.to_detail(
            classroom,
            include_code=is_teacher,
            deck_ids=await self._classrooms.shared_deck_ids(classroom.id),
            assignment_count=counts[classroom.id][1],
        )

    # -- teacher actions -------------------------------------------------
    async def create(
        self, teacher: User, *, name: str, description: str = "", meaning_language: str | None = None
    ) -> Classroom:
        teacher_id = as_uuid(teacher.id)
        if teacher_id is None:
            raise ClassroomError("Not signed in.")
        classroom = await self._classrooms.create(
            teacher_id=teacher_id,
            name=_clean(name),
            description=description.strip(),
            meaning_language=meaning_language,
        )
        classroom.teacher = await self._session.get(models.User, teacher_id)
        return ClassroomRepository.to_domain(classroom, include_code=True)

    async def update(
        self,
        classroom_id: str,
        teacher: User,
        *,
        name: str | None = None,
        description: str | None = None,
        archived: bool | None = None,
        meaning_language: str | None = None,
        regenerate_code: bool = False,
    ) -> Classroom:
        classroom = await self._owned(classroom_id, teacher)
        if name is not None:
            classroom.name = _clean(name)
        if description is not None:
            classroom.description = description.strip()
        if archived is not None:
            classroom.archived = archived
        if meaning_language is not None:
            classroom.meaning_language = meaning_language
        if regenerate_code:
            # Locks out anyone who was passed the old code.
            classroom.join_code = generate_join_code()
        await self._session.flush()

        counts = await self._classrooms.counts([classroom.id])
        return ClassroomRepository.to_domain(
            classroom, include_code=True, member_count=counts[classroom.id][0],
            assignment_count=counts[classroom.id][1],
        )

    async def delete(self, classroom_id: str, teacher: User) -> None:
        await self._classrooms.delete(await self._owned(classroom_id, teacher))

    async def remove_member(self, classroom_id: str, teacher: User, student_id: str) -> None:
        classroom = await self._owned(classroom_id, teacher)
        parsed = as_uuid(student_id)
        if parsed is None or not await self._classrooms.remove_member(classroom.id, parsed):
            raise ClassroomError("That student is not in this class.")

    # -- student actions -------------------------------------------------
    async def join(self, student: User, join_code: str) -> Classroom:
        classroom = await self._classrooms.get_by_join_code(join_code)
        if classroom is None:
            raise ClassroomError("No class has that code.")
        if classroom.archived:
            raise ClassroomError("That class is no longer taking students.")

        student_id = as_uuid(student.id)
        if student_id is None:
            raise ClassroomError("Not signed in.")
        if str(classroom.teacher_id) == student.id:
            raise ClassroomError("You already teach this class.")
        if not await self._classrooms.add_member(classroom, student_id):
            raise ClassroomError("You are already in this class.")

        counts = await self._classrooms.counts([classroom.id])
        return ClassroomRepository.to_domain(
            classroom, include_code=False, member_count=counts[classroom.id][0],
            assignment_count=counts[classroom.id][1],
        )

    async def leave(self, classroom_id: str, student: User) -> None:
        parsed_class = as_uuid(classroom_id)
        parsed_student = as_uuid(student.id)
        if parsed_class is None or parsed_student is None:
            raise ClassroomError("Class was not found.")
        if not await self._classrooms.remove_member(parsed_class, parsed_student):
            raise ClassroomError("You are not in this class.")

    # -- deck sharing ----------------------------------------------------
    async def share_deck(self, classroom_id: str, teacher: User, deck_id: str) -> None:
        classroom = await self._owned(classroom_id, teacher)
        deck = await self._decks.resolve(deck_id)
        if deck is None or str(deck.owner_id) != teacher.id:
            raise ClassroomError("You can only share decks you own.")
        # Added to this class; any other class it is shared with keeps it.
        await self._classrooms.share_deck(classroom.id, deck.id)
        await self._session.flush()

    async def unshare_deck(self, classroom_id: str, teacher: User, deck_id: str) -> None:
        classroom = await self._owned(classroom_id, teacher)
        deck = await self._decks.resolve(deck_id)
        if deck is None or str(deck.owner_id) != teacher.id:
            raise ClassroomError("You can only manage decks you own.")
        if not await self._classrooms.unshare_deck(classroom.id, deck.id):
            raise ClassroomError("That deck is not shared with this class.")
        await self._session.flush()


def _clean(name: str) -> str:
    cleaned = " ".join(name.split())
    if not cleaned:
        raise ClassroomError("Give the class a name.")
    return cleaned[:MAX_NAME_LENGTH]
