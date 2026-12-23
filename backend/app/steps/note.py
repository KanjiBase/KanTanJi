"""A short message or a web link."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.steps.base import StepError, StepKind


class NoteSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(default="", max_length=10_000)
    url: str | None = Field(default=None, max_length=2048)

    @field_validator("text")
    @classmethod
    def _trimmed(cls, value: str) -> str:
        return value.strip()

    @field_validator("url")
    @classmethod
    def _web_link(cls, value: str | None) -> str | None:
        # Students open it, so nothing that would run in the app's own page.
        value = (value or "").strip() or None
        if value and not value.lower().startswith(("https://", "http://")):
            raise ValueError("A link starts with https:// or http://.")
        return value


class NoteStep(StepKind[NoteSettings]):
    key = "note"
    Settings = NoteSettings

    def can_be_done(self, step) -> bool:
        return False

    async def columns(self, given, place) -> dict:
        title, settings = given.title.strip(), self.checked_settings(given.settings)
        if not (title or settings):
            raise StepError("A note needs a title, some text or a link.")
        return {"title": title, "settings": settings}
