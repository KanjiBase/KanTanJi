"""A handout: a file of the class to look at or download."""

from __future__ import annotations

import uuid

from pydantic import Field

from app.db import models
from app.repositories.classroom_repository import as_uuid
from app.steps.base import Place, StepError
from app.steps.marked import MarkedSettings, MarkedStep


class FileSettings(MarkedSettings):
    #: What to do with it.
    text: str = Field(default="", max_length=2000)


class FileStep(MarkedStep[FileSettings]):
    key = "file"
    Settings = FileSettings

    async def columns(self, given, place) -> dict:
        file = await self._file(as_uuid(given.file_id or ""), place)
        return {
            "title": given.title.strip(), "settings": self.marked_settings(given, place), "file_id": file.id,
        }

    async def _file(self, file_id: uuid.UUID | None, place: Place) -> models.ClassFile:
        """Of the class; for homework and tests, which several classes may
        have, of any class of the teacher."""
        file = await place.files.by_id(file_id) if file_id else None
        if place.where == "unit":
            if file is None or file.classroom_id != place.room.id:
                raise StepError("Choose a file of this class.")
        elif file is None or file.owner_id != place.teacher_id:
            raise StepError("Choose a file of one of your classes.")
        return file

    def shown(self, step) -> dict:
        file = step.file
        return {
            "title": step.title,
            "file": {"id": str(file.id), "name": file.name, "mime": file.mime, "size": file.size},
        }

    def copied(self, step, copies) -> dict:
        return {**super().copied(step, copies), "file_id": copies.get(step.file_id, step.file_id)}
