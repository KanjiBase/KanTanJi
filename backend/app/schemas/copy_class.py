from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.models.curriculum import Opening
from app.services.curriculum_dates import CopyMode


class CopyPreviewRequest(BaseModel):
    mode: CopyMode = CopyMode.weekdays
    #: On the teacher's calendar. Not needed without dates.
    start: date | None = None
    #: For ``fit``: the last day a unit may open on.
    end: date | None = None
    time_zone: str = Field(default="UTC", max_length=64)

    @model_validator(mode="after")
    def _complete(self) -> CopyPreviewRequest:
        if self.mode is not CopyMode.undated and self.start is None:
            raise ValueError("Say when the new class starts.")
        if self.mode is CopyMode.fit and self.end is None:
            raise ValueError("Say when the new class ends.")
        return self


class PlannedUnit(BaseModel):
    #: The unit it is a copy of.
    id: str
    title: str
    old_opens_at: AwareDatetime | None
    opening: Opening
    opens_at: AwareDatetime | None


class PlannedWork(BaseModel):
    """Whatever has dates of its own: homework, a test, or a step that opens
    later than its unit (``available_from``)."""

    kind: Literal["homework", "test", "step"]
    #: The homework, test or step it is a copy of.
    id: str
    title: str
    unit_id: str | None
    old_available_from: AwareDatetime | None
    old_due_at: AwareDatetime | None
    available_from: AwareDatetime | None
    due_at: AwareDatetime | None
    #: It shows answers on closing, so it has to close.
    needs_deadline: bool


class CopyPlan(BaseModel):
    units: list[PlannedUnit]
    work: list[PlannedWork]


class CopiedUnit(BaseModel):
    id: str = Field(max_length=64)
    opening: Opening
    opens_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _dated(self) -> CopiedUnit:
        if (self.opening is Opening.at) != (self.opens_at is not None):
            raise ValueError("A unit that opens on a date needs one, and another has none.")
        return self


class CopiedWork(BaseModel):
    id: str = Field(max_length=64)
    available_from: AwareDatetime | None = None
    due_at: AwareDatetime | None = None


class CopyClassRequest(BaseModel):
    """The new class, and the plan from the preview as the teacher left it."""

    name: str = Field(min_length=1, max_length=96)
    description: str = ""
    meaning_language: str | None = Field(default=None, min_length=1, max_length=16)
    units: Annotated[list[CopiedUnit], Field(max_length=500)]
    work: Annotated[list[CopiedWork], Field(max_length=2000)]
    #: Homework and tests outside any unit would be set at once. With this they
    #: wait in one more unit of this title, without a date.
    loose_unit_title: str | None = Field(default=None, min_length=1, max_length=128)
    archive_old: bool = False
