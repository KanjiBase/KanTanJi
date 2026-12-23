from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, field_validator, model_validator

from app.models.curriculum import Opening, UnitItemKind

_LessonKeys = Annotated[list[Annotated[str, Field(max_length=64)]], Field(max_length=200)]


class UnitItemInput(BaseModel):
    kind: UnitItemKind
    deck_id: str | None = Field(default=None, max_length=128)
    #: Omit (or leave empty) for the whole deck.
    lesson_keys: _LessonKeys | None = None
    assignment_id: str | None = Field(default=None, max_length=64)
    test_id: str | None = Field(default=None, max_length=64)
    title: str = Field(default="", max_length=128)
    text: str = Field(default="", max_length=10_000)
    url: str | None = Field(default=None, max_length=2048)

    @field_validator("url")
    @classmethod
    def _web_link(cls, value: str | None) -> str | None:
        # Students open it, so nothing that would run in the app's own page.
        value = (value or "").strip() or None
        if value and not value.lower().startswith(("https://", "http://")):
            raise ValueError("A link starts with https:// or http://.")
        return value

    @model_validator(mode="after")
    def _says_something(self) -> UnitItemInput:
        if self.kind is UnitItemKind.note and not (self.title.strip() or self.text.strip() or self.url):
            raise ValueError("A note needs a title, some text or a link.")
        return self


class UnitInput(BaseModel):
    """A whole unit; on an update everything in it is replaced."""

    title: str = Field(min_length=1, max_length=128)
    opening: Opening = Opening.now
    opens_at: AwareDatetime | None = None
    items: list[UnitItemInput] = Field(default=[], max_length=50)

    @model_validator(mode="after")
    def _complete(self) -> UnitInput:
        if not self.title.strip():
            raise ValueError("Give the unit a title.")
        if self.opening is Opening.at and self.opens_at is None:
            raise ValueError("Say when the unit opens.")
        return self


class ReorderUnitsRequest(BaseModel):
    unit_ids: list[str] = Field(max_length=500)


class MoveUnitsRequest(BaseModel):
    #: Negative moves them earlier.
    days: int = Field(ge=-366, le=366)
    #: The teacher's, such as ``Europe/Prague``: the time of day stays the same there.
    time_zone: str = Field(max_length=64)


class BuildUnitsRequest(BaseModel):
    deck_id: str = Field(min_length=1, max_length=128)
    #: Omit (or leave empty) for all of them.
    lesson_keys: _LessonKeys | None = None
    lessons_per_unit: int = Field(default=1, ge=1, le=50)
    opening: Opening = Opening.later
    #: With ``at``: when the first opens, and the weekdays they open on (0 is
    #: Monday; none is a week apart).
    first_at: AwareDatetime | None = None
    weekdays: list[Annotated[int, Field(ge=0, le=6)]] = Field(default=[], max_length=7)
    time_zone: str = Field(default="UTC", max_length=64)

    @model_validator(mode="after")
    def _complete(self) -> BuildUnitsRequest:
        if self.opening is Opening.at and self.first_at is None:
            raise ValueError("Say when the first unit opens.")
        return self


WorkOfDeletedUnit = Literal["keep", "delete"]
