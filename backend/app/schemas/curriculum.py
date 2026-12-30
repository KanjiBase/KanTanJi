from __future__ import annotations

import enum
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.models.curriculum import Opening

_LessonKeys = Annotated[list[Annotated[str, Field(max_length=64)]], Field(max_length=200)]
Character = Annotated[str, Field(min_length=1, max_length=2)]


class ConditionInput(BaseModel):
    unit_id: str | None = Field(default=None, max_length=64)
    step_id: str | None = Field(default=None, max_length=64)
    handed_in: bool = False

    @model_validator(mode="after")
    def _one(self) -> ConditionInput:
        if (self.unit_id is None) == (self.step_id is None):
            raise ValueError("Say which unit or which step comes first.")
        return self


_Conditions = Annotated[list[ConditionInput], Field(max_length=20)]


class StepInput(BaseModel):
    """What a step's kind needs of these is up to it (``app.steps``)."""

    kind: str = Field(max_length=16)
    #: Not before this, however long its unit has been open.
    opens_at: AwareDatetime | None = None
    #: What a student has to do first.
    after: _Conditions = []
    title: str = Field(default="", max_length=128)
    settings: dict[str, Any] = {}
    deck_id: str | None = Field(default=None, max_length=128)
    assignment_id: str | None = Field(default=None, max_length=64)
    test_id: str | None = Field(default=None, max_length=64)
    file_id: str | None = Field(default=None, max_length=64)


class UnitInput(BaseModel):
    """A unit itself; its steps are changed one by one."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=128)
    opening: Opening = Opening.now
    opens_at: AwareDatetime | None = None
    #: Empty: not said.
    characters: list[Character] | None = Field(default=None, max_length=3000)
    #: What a student has to do before it opens to them.
    after: _Conditions = []

    @model_validator(mode="after")
    def _complete(self) -> UnitInput:
        if not self.title.strip():
            raise ValueError("Give the unit a title.")
        if self.opening is Opening.at and self.opens_at is None:
            raise ValueError("Say when the unit opens.")
        return self


class NewUnit(UnitInput):
    items: list[StepInput] = Field(default=[], max_length=50)


class PlaceStepRequest(BaseModel):
    """Where a step moves to: a unit of the class, and before how many others."""

    unit_id: str = Field(max_length=64)
    position: int = Field(ge=0, le=1000)


class ReorderUnitsRequest(BaseModel):
    unit_ids: list[str] = Field(max_length=500)


class MoveUnitsRequest(BaseModel):
    #: Negative moves them earlier.
    days: int = Field(ge=-366, le=366)
    #: The teacher's, such as ``Europe/Prague``: the time of day stays the same there.
    time_zone: str = Field(max_length=64)


class Pace(str, enum.Enum):
    lessons = "lessons"
    characters = "characters"


class PlanRequest(BaseModel):
    """Units worked out from the order a deck teaches its kanji in."""

    deck_id: str = Field(min_length=1, max_length=128)
    #: Only these lessons; or from one kanji to another, both included. Left
    #: out: from the first, to the last.
    lesson_keys: _LessonKeys | None = None
    first_character: Character | None = None
    last_character: Character | None = None
    #: Of those, only these.
    characters: list[Character] | None = Field(default=None, max_length=3000)
    #: So many lessons, or so many kanji, to a unit. The last may have fewer.
    pace: Pace = Pace.lessons
    size: int = Field(default=1, ge=1, le=500)
    opening: Opening = Opening.later
    #: With ``at``: when the first opens, and the weekdays they open on (0 is
    #: Monday; none is a week apart).
    first_at: AwareDatetime | None = None
    weekdays: list[Annotated[int, Field(ge=0, le=6)]] = Field(default=[], max_length=7)
    time_zone: str = Field(default="UTC", max_length=64)
    #: The exercises each unit gets (``app.exercises``); ``None`` is one the
    #: student chooses.
    exercises: list[Annotated[str, Field(max_length=32)] | None] = Field(default=[None], max_length=10)
    #: Ask only words whose kanji are all taught by the end of the unit.
    readable: bool = False
    #: What each unit's homework, and each test, is called, before the unit's
    #: title; ``None``: no homework, or no tests. Homework has the unit's
    #: exercises and is due when the next unit opens. A test comes with every so
    #: many units and asks drawn questions about them.
    homework: str | None = Field(default=None, min_length=1, max_length=60)
    test: str | None = Field(default=None, min_length=1, max_length=60)
    test_every: int = Field(default=4, ge=1, le=50)
    #: Only as many units; the rest of the range stays unplanned.
    limit: int | None = Field(default=None, ge=1, le=200)

    @model_validator(mode="after")
    def _complete(self) -> PlanRequest:
        if self.opening is Opening.at and self.first_at is None:
            raise ValueError("Say when the first unit opens.")
        return self


class PlannedClassUnit(BaseModel):
    title: str
    characters: list[str]
    opens_at: datetime | None = None


class PlanPreview(BaseModel):
    units: list[PlannedClassUnit]


WorkOfDeletedUnit = Literal["keep", "delete"]
