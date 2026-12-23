"""A Japanese passage, read in the app with the furigana and meaning of its words."""

from __future__ import annotations

from pydantic import Field

from app.steps.base import StepError
from app.steps.marked import MarkedSettings, MarkedStep


class ReadingSettings(MarkedSettings):
    #: As long as the analyser takes at once (``Settings.max_analyze_length``).
    text: str = Field(default="", max_length=5000)


class ReadingStep(MarkedStep[ReadingSettings]):
    key = "reading"
    Settings = ReadingSettings

    async def columns(self, given, place) -> dict:
        settings = self.checked_settings(given.settings)
        if not settings.get("text", "").strip():
            raise StepError("Paste the text to read.")
        return {"title": given.title.strip(), "settings": settings}
