"""The files of a class: handouts its teacher uploads and students open.

They are private. Opening one takes two steps, because a browser sends no
authorisation with a link: whoever may see the file asks for a link, which is
signed and works for a few minutes.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import create_access_token, decode_token
from app.db import models
from app.models.class_file import ClassFile, ClassFiles, FileLink
from app.models.user import User
from app.repositories.assessment_repository import AssessmentRepository
from app.repositories.class_file_repository import ClassFileRepository
from app.repositories.classroom_repository import ClassroomRepository, as_uuid
from app.services.auth_service import jwt_config
from app.services.class_file_types import ALLOWED, class_file_type, named_as
from app.services.homework_results import HomeworkResults, open_parts
from app.services.unit_access import UnitAccess
from common.storage import LocalStorage

LINK_SECONDS = 5 * 60
#: Neither opens the account a login token does, nor the other way round.
LINK_AUDIENCE = "kantanji-file"
MAX_FILES = 500


class ClassFileError(Exception):
    pass


@dataclass(frozen=True)
class Content:
    path: Path
    name: str
    mime: str


def _megabytes(size: int) -> int:
    return size // (1024 * 1024)


def _clean_name(name: str, mime: str) -> str:
    """Without folders or control characters, whichever system it comes from,
    and with the ending of its type."""
    name = PureWindowsPath(PurePosixPath(name).name).name
    cleaned = "".join(one for one in name if one.isprintable()).strip(" .")[:240]
    return named_as(cleaned, mime) if cleaned else ""


class ClassFileService:
    def __init__(
        self,
        session: AsyncSession,
        files: ClassFileRepository,
        classrooms: ClassroomRepository,
        access: UnitAccess,
        assessments: AssessmentRepository,
        results: HomeworkResults,
        settings: Settings,
    ) -> None:
        self._session = session
        self._files = files
        self._classrooms = classrooms
        self._access = access
        self._assessments = assessments
        self._results = results
        self._settings = settings
        self._storage = LocalStorage(settings.class_files_dir)
        self._links = replace(jwt_config(settings), audience=LINK_AUDIENCE)

    # -- reading ---------------------------------------------------------
    async def list(self, classroom_id: str, user: User) -> ClassFiles:
        """All of them for the teacher; for a student those that are always
        available and those in what is open to them."""
        room = await self._classrooms.get(classroom_id)
        teaches = room is not None and str(room.teacher_id) == user.id
        if room is None or not (teaches or await self._classrooms.is_member(room.id, uuid.UUID(user.id))):
            raise ClassFileError("Class was not found.")
        found = await self._seen(room, user, teaches)
        return ClassFiles(
            files=[_file(row, units) for row, units in found],
            used=await self._files.used_by(room.teacher_id) if teaches else None,
            quota=self._settings.class_files_quota if teaches else None,
            max_size=self._settings.class_file_max_bytes if teaches else None,
        )

    async def _seen(
        self, room: models.Classroom, user: User, teaches: bool
    ) -> list[tuple[models.ClassFile, list[str]]]:
        """Those somebody may open, with the units and homework they are in."""
        opened = None if teaches else (await self._access.of([room.id], user)).steps
        units = (await self._classrooms.units([room.id], reread=False))[room.id]
        used: dict[uuid.UUID, dict[str, None]] = {}
        for unit in units:
            for step in unit.steps:
                if step.file_id and (opened is None or step.id in opened):
                    used.setdefault(step.file_id, {})[unit.title] = None
        rows = await self._files.of_class(room.id)
        for file_id, titles in (await self._in_work({row.id for row in rows}, None if teaches else user)).items():
            used.setdefault(file_id, {}).update(titles)
        return [
            (row, list(used.get(row.id, {})))
            for row in rows
            if teaches or row.always_available or row.id in used
        ]

    async def _in_work(
        self, file_ids: set[uuid.UUID], student: User | None, *, sitting: bool = False
    ) -> dict[uuid.UUID, dict[str, None]]:
        """By file, the homework and tests it is in; only what has opened to a
        student. What goes with a test they get while sitting it, not before."""
        found: dict[uuid.UUID, dict[str, None]] = {}

        def add(parts: Iterable[models.Step], title: str) -> None:
            for part in parts:
                if part.file_id in file_ids:
                    found.setdefault(part.file_id, {})[title] = None

        papers = {test.id: test for test in await self._assessments.tests_showing(file_ids)}
        now = datetime.now(timezone.utc)
        for test in papers.values():
            starts = test.available_from is None or test.available_from <= now
            if student is None or (sitting and starts and await self._access.opened_to(test, student)):
                add(test.parts, test.title)
        for work in await self._assessments.homework_showing(file_ids, papers):
            if student is None:
                add(work.parts, work.title)
            elif await self._access.opened_to(work, student):
                [mine] = (await self._results.of([work], [uuid.UUID(student.id)])).values()
                reached = open_parts(work, next(iter(mine), None))
                parts = [part for part in work.parts if part.id in reached]
                add(parts, work.title)
                for part in parts:
                    if sitting and part.test_id in papers:
                        add(papers[part.test_id].parts, work.title)
        return found

    async def link(self, file_id: str, user: User) -> FileLink:
        parsed = as_uuid(file_id)
        file = await self._files.by_id(parsed) if parsed else None
        if file is None or not await self._may_open(file, user):
            raise ClassFileError("File was not found.")
        token = create_access_token(str(file.id), config=self._links, ttl_seconds=LINK_SECONDS)
        return FileLink(path=f"/files/{file.id}/content?token={token}")

    async def _may_open(self, file: models.ClassFile, user: User) -> bool:
        if str(file.owner_id) == user.id:
            return True
        room = await self._classrooms.get(str(file.classroom_id))
        if await self._access.member_of([room], user):
            if any(row.id == file.id for row, _ in await self._seen(room, user, teaches=False)):
                return True
        # Homework and tests may be set for other classes than the file's.
        return bool(await self._in_work({file.id}, user, sitting=True))

    async def content(self, file_id: str, token: str) -> Content:
        claims = decode_token(token, config=self._links)
        if claims is None or claims.subject != file_id:
            raise ClassFileError("This link has expired. Open the file from the class again.")
        file = await self._files.by_id(uuid.UUID(claims.subject))
        path = self._storage.path(file.digest) if file else None
        if path is None:
            raise ClassFileError("File was not found.")
        return Content(path, file.name, file.mime)

    # -- the teacher's changes ---------------------------------------------
    async def add(self, classroom_id: str, teacher: User, name: str, raw: bytes) -> ClassFile:
        room = await self._owned(classroom_id, teacher)
        most = self._settings.class_file_max_bytes
        if len(raw) > most:
            raise ClassFileError(f"A file can have at most {_megabytes(most)} MB.")
        if not raw:
            raise ClassFileError("The file is empty.")
        # Off the loop: others do not wait while an Office file is read.
        mime = await asyncio.to_thread(class_file_type, raw)
        if mime is None:
            raise ClassFileError(f"That type of file cannot be used. A class can have {ALLOWED} files.")
        if not await self._files.lock_room_of(room.teacher_id):
            raise ClassFileError("Class was not found.")
        if len(await self._files.of_class(room.id)) >= MAX_FILES:
            raise ClassFileError(f"A class can have at most {MAX_FILES} files.")
        digest = self._storage.digest(raw)
        quota = self._settings.class_files_quota
        if not await self._files.owns(room.teacher_id, digest):
            if await self._files.used_by(room.teacher_id) + len(raw) > quota:
                raise ClassFileError(
                    f"Your files take more than {_megabytes(quota)} MB together. Delete some you no longer need."
                )
        await self._files.lock_content(digest)
        self._storage.put(raw)
        row = await self._files.add(
            classroom_id=room.id, owner_id=room.teacher_id, digest=digest, name=_clean_name(name, mime) or named_as("file", mime),
            mime=mime, size=len(raw), always_available=False,
        )
        return _file(row, [])

    async def change(
        self, classroom_id: str, file_id: str, teacher: User, *, name: str | None, always_available: bool | None
    ) -> ClassFiles:
        file = await self._file(classroom_id, file_id, teacher)
        if name is not None:
            cleaned = _clean_name(name, file.mime)
            if not cleaned:
                raise ClassFileError("Give the file a name.")
            file.name = cleaned
        if always_available is not None:
            file.always_available = always_available
        await self._session.flush()
        return await self.list(classroom_id, teacher)

    async def delete(self, classroom_id: str, file_id: str, teacher: User) -> ClassFiles:
        """With the steps that show it."""
        file = await self._file(classroom_id, file_id, teacher)
        await self._files.delete(file)
        await self.forget([file.digest])
        self._session.expire_all()
        return await self.list(classroom_id, teacher)

    async def digests_of(self, classroom_id: str) -> list[str]:
        room = as_uuid(classroom_id)
        return [file.digest for file in await self._files.of_class(room)] if room else []

    async def digests_owned_by(self, user: User) -> list[str]:
        """For deleting the account: from now on it uploads nothing more."""
        await self._files.lock_room_of(uuid.UUID(user.id))
        return await self._files.digests_owned_by(uuid.UUID(user.id))

    async def forget(self, digests: Iterable[str]) -> None:
        """Delete the content that no class has any more, once its rows are gone."""
        await self._session.flush()
        # In one order, so that two classes deleted at once do not wait for each other.
        for digest in sorted(set(digests)):
            await self._files.lock_content(digest)
            if not await self._files.in_use([digest]):
                self._storage.delete(digest)

    # -- checks ------------------------------------------------------------
    async def _owned(self, classroom_id: str, teacher: User) -> models.Classroom:
        room = await self._classrooms.get(classroom_id)
        if room is None or str(room.teacher_id) != teacher.id:
            raise ClassFileError("Class was not found.")
        return room

    async def _file(self, classroom_id: str, file_id: str, teacher: User) -> models.ClassFile:
        file = await self._files.get((await self._owned(classroom_id, teacher)).id, as_uuid(file_id))
        if file is None:
            raise ClassFileError("File was not found.")
        return file


def _file(row: models.ClassFile, units: list[str]) -> ClassFile:
    return ClassFile(
        id=str(row.id), name=row.name, mime=row.mime, size=row.size, created_at=row.created_at,
        always_available=row.always_available, units=units,
    )
