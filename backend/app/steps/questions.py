"""Questions the teacher wrote, or had drawn from a deck and then kept."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.classroom import ResultsShown
from app.steps.base import Place, StepError, StepKind


class QuestionsSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: In homework; a test says these for all of it.
    max_attempts: int | None = Field(default=None, ge=1, le=100)
    results_shown: ResultsShown = ResultsShown.after_submit
    #: What they were drawn from, to draw again: ``deck_id`` and the settings of
    #: an exercise. Only its teacher sees it.
    drawn_from: dict[str, Any] | None = Field(default=None, max_length=20)


class QuestionsStep(StepKind[QuestionsSettings]):
    key = "questions"
    Settings = QuestionsSettings
    places = frozenset({"homework", "test"})
    graded = True
    asks = True

    async def columns(self, given, place: Place) -> dict:
        settings = QuestionsSettings.model_validate(self.checked_settings(given.settings))
        if place.where == "test":
            settings.max_attempts, settings.results_shown = None, ResultsShown.after_submit
        elif settings.results_shown is ResultsShown.after_last_attempt and settings.max_attempts is None:
            raise StepError("Answers shown after the last attempt need a limit on attempts.")
        return {"title": given.title.strip(), "settings": self.checked_settings(settings.model_dump())}

    def shown(self, step) -> dict:
        return {
            "title": step.title,
            "settings": {name: value for name, value in step.settings.items() if name != "drawn_from"},
        }

    def rules(self, step):
        settings = self.settings_of(step)
        return settings.results_shown, settings.max_attempts
