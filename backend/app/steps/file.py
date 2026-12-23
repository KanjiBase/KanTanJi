"""A handout: a file of the class to look at or download."""

from __future__ import annotations

from pydantic import Field

from app.repositories.classroom_repository import as_uuid
from app.steps.base import StepError
from app.steps.marked import MarkedSettings, MarkedStep


class FileSettings(MarkedSettings):
    #: What to do with it.
    text: str = Field(default="", max_length=2000)


class FileStep(MarkedStep[FileSettings]):
    key = "file"
    Settings = FileSettings

    async def columns(self, given, place) -> dict:
        file = await place.files.get(place.room.id, as_uuid(given.file_id or ""))
        if file is None:
            raise StepError("Choose a file of this class.")
        return {
            "title": given.title.strip(), "settings": self.checked_settings(given.settings), "file_id": file.id,
        }

    def shown(self, step) -> dict:
        file = step.file
        return {
            "title": step.title,
            "file": {"id": str(file.id), "name": file.name, "mime": file.mime, "size": file.size},
        }

    def copied(self, step, copies) -> dict:
        return {**super().copied(step, copies), "file_id": copies.get(step.file_id, step.file_id)}
