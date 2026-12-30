"""Classrooms: who runs them, who is in them, and what is shared with them."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.classroom import Classroom, ClassroomDetail, PublicClass
from app.models.user import User
from app.repositories.classroom_repository import ClassroomRepository, as_uuid, generate_join_code
from app.repositories.deck_repository import DeckRepository
from app.services.curator import acts_for
from app.services.unit_access import UnitAccess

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
        access: UnitAccess,
    ) -> None:
        self._session = session
        self._classrooms = classrooms
        self._decks = decks
        self._access = access

    # -- access ----------------------------------------------------------
    async def _owned(self, classroom_id: str, teacher: User) -> models.Classroom:
        classroom = await self._classrooms.get(classroom_id)
        if classroom is None or not acts_for(classroom.teacher_id, teacher):
            # Someone else's class is indistinguishable from a missing one.
            raise ClassroomError("Class was not found.")
        return classroom

    async def _visible(self, classroom_id: str, user: User) -> tuple[models.Classroom, bool]:
        """The class plus whether this user teaches it."""
        classroom = await self._classrooms.get(classroom_id)
        if classroom is None:
            raise ClassroomError("Class was not found.")
        if acts_for(classroom.teacher_id, user):
            return classroom, True
        student_id = as_uuid(user.id)
        if student_id and await self._classrooms.is_member(classroom.id, student_id):
            return classroom, False
        raise ClassroomError("Class was not found.")

    async def _one(self, classroom: models.Classroom) -> Classroom:
        """As its teacher sees it."""
        [result] = await self._classrooms.to_domain([classroom], include_code=True)
        return result

    # -- reading ---------------------------------------------------------
    async def list_for(self, user: User) -> list[Classroom]:
        """The classes the user teaches, then those they joined: a teacher may
        be a student in a colleague's class."""
        user_id = as_uuid(user.id)
        if user_id is None:
            return []

        taught = await self._classrooms.for_teacher(user_id) if user.can_teach else []
        joined = await self._classrooms.for_student(user_id)
        return [
            *await self._classrooms.to_domain(taught, include_code=True),
            *await self._classrooms.to_domain(
                joined,
                include_code=False,
                access=await self._access.of([room.id for room in joined], user),
                viewer=user_id,
            ),
        ]

    async def one(self, classroom_id: str, teacher: User) -> Classroom:
        return await self._one(await self._owned(classroom_id, teacher))

    async def detail(self, classroom_id: str, user: User) -> ClassroomDetail:
        classroom, is_teacher = await self._visible(classroom_id, user)
        access = None if is_teacher else await self._access.of([classroom.id], user)
        return await self._classrooms.to_detail(
            classroom, for_teacher=is_teacher, access=access, viewer=None if is_teacher else as_uuid(user.id)
        )

    async def public(self, user: User) -> list[PublicClass]:
        """The public classes anyone can join, and whether this user has."""
        rooms = await self._classrooms.public()
        counts = await self._classrooms.counts([room.id for room in rooms])
        units = await self._classrooms.units([room.id for room in rooms], reread=False)
        joined = set(await self._classrooms.member_classroom_ids(uuid.UUID(user.id)))
        orderings = await self._classrooms.orderings(rooms)
        return [
            PublicClass(
                id=str(room.id),
                name=room.name,
                ordering=orderings.get(room.ordering_id),
                unit_count=len(units[room.id]),
                member_count=counts[room.id][0],
                joined=room.id in joined,
            )
            for room in rooms
        ]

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
        return await self._one(classroom)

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

        return await self._one(classroom)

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

        [result] = await self._classrooms.to_domain(
            [classroom], include_code=False, access=await self._access.of([classroom.id], student), viewer=student_id
        )
        return result

    async def enrol(self, student: User, classroom_id: str) -> Classroom:
        """Join a public class, which needs no code."""
        classroom = await self._classrooms.get(classroom_id)
        if classroom is None or not classroom.public:
            raise ClassroomError("Class was not found.")
        if classroom.archived:
            raise ClassroomError("That class is no longer taking students.")
        student_id = uuid.UUID(student.id)
        if not await self._classrooms.add_member(classroom, student_id):
            raise ClassroomError("You are already in this class.")
        [result] = await self._classrooms.to_domain(
            [classroom], include_code=False, access=await self._access.of([classroom.id], student), viewer=student_id
        )
        return result

    async def set_start(
        self, classroom_id: str, student: User, unit_id: str | None, *, character: str | None = None
    ) -> Classroom:
        """Where a learner starts in a public class: what is before it counts
        as done. ``None``: from its first unit. ``character``: from the first
        unit about that kanji."""
        classroom = await self._classrooms.get(classroom_id)
        student_id = uuid.UUID(student.id)
        if classroom is None or not await self._classrooms.is_member(classroom.id, student_id):
            raise ClassroomError("Class was not found.")
        if not classroom.public:
            raise ClassroomError("Only in a public class does each learner choose where to start.")
        start = None
        if unit_id is not None or character is not None:
            units = (await self._classrooms.units([classroom.id], reread=False))[classroom.id]
            found = next(
                (
                    unit
                    for unit in units
                    if (str(unit.id) == unit_id if unit_id else character in (unit.characters or ()))
                ),
                None,
            )
            if found is None:
                raise ClassroomError(
                    "That unit is not in this class." if unit_id else f"No unit of this class is about {character}."
                )
            start = None if found is units[0] else found.id
        await self._classrooms.set_start(classroom.id, student_id, start)
        [result] = await self._classrooms.to_domain(
            [classroom], include_code=False, access=await self._access.of([classroom.id], student), viewer=student_id
        )
        return result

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
