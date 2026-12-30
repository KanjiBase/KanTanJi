"""What is only looked at: done once the student says so, if they are asked to."""

from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel, ConfigDict

from app.schemas.curriculum import StepInput
from app.steps.base import Place, StepKind, one_each


class MarkedSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: Students say when they are done with it.
    mark: bool = False


M = TypeVar("M", bound=MarkedSettings)


class MarkedStep(StepKind[M]):
    def marked_settings(self, given: StepInput, place: Place) -> dict:
        """Nobody marks a part of a test: it is handed in as a whole."""
        asked = {} if place.where != "test" else {"mark": False}
        return self.checked_settings({**given.settings, **asked})

    def can_be_done(self, step) -> bool:
        return self.settings_of(step).mark

    def is_marked(self, step) -> bool:
        return self.settings_of(step).mark

    async def progress(self, steps, learners, records) -> dict:
        asked = [step for step in steps if self.is_marked(step)]
        marked = await records.curricula.marked(learners, [step.id for step in asked])
        return {step.id: one_each(marked, step.id) for step in asked}
