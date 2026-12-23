from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class FileOfStep(BaseModel):
    """The file of a handout, as its step shows it."""

    id: str
    name: str
    mime: str
    size: int


class ClassFile(FileOfStep):
    created_at: datetime
    #: Students have it whatever is open in the plan.
    always_available: bool
    #: Titles of the units it is in; for a student, of those open to them.
    units: list[str] = []


class ClassFiles(BaseModel):
    files: list[ClassFile]
    #: For the teacher: how much of their room all their files take, in bytes.
    used: int | None = None
    quota: int | None = None
    max_size: int | None = None


class FileLink(BaseModel):
    """Opens the file for whoever has it, for a few minutes. Relative to the API."""

    path: str
