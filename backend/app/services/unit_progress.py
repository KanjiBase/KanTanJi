"""How far learners are with the units of a curriculum.

Worked out from what is recorded anyway — answers, homework passed, tests
handed in — so work synced late counts, and so does what a learner did before
the unit existed. What counts as done is up to each kind of step (``app.steps``).
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from app.db import models
from app.models.user import User
from app.repositories.curriculum_repository import CurriculumRepository
from app.services.deck_catalog import DeckCatalog
from app.services.homework_results import HomeworkResults
from app.steps.base import Records, StepProgress
from app.steps.registry import step_kinds


class UnitProgress:
    def __init__(self, curricula: CurriculumRepository, homework: HomeworkResults, catalog: DeckCatalog) -> None:
        self._curricula = curricula
        self._homework = homework
        self._catalog = catalog

    async def of(
        self, steps: Sequence[models.Step], learners: list[uuid.UUID], viewer: User
    ) -> dict[uuid.UUID, StepProgress]:
        """By step, those that can be finished."""
        records = Records(self._curricula, self._homework, self._catalog, viewer)
        progress: dict[uuid.UUID, StepProgress] = {}
        for kind in step_kinds():
            if own := [step for step in steps if step.kind == kind.key]:
                progress |= await kind.progress(own, learners, records)
        return progress
