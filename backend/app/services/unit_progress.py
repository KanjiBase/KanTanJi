"""How far learners are with the units of a curriculum.

Worked out from what is recorded anyway — answers, homework passed, tests
handed in — so work synced late counts, and so does what a learner did before
the unit existed.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from app.db import models
from app.exercises.items import ref_of
from app.models.curriculum import UnitItemKind
from app.models.user import User
from app.repositories.curriculum_repository import CurriculumRepository
from app.repositories.deck_repository import public_id
from app.services.deck_catalog import DeckCatalog


@dataclass
class ItemProgress:
    #: Words of its lessons; one for homework or a test.
    total: int
    #: How many of them each learner has done. Nobody with none is listed.
    done: dict[uuid.UUID, int]

    def finished(self, learner: uuid.UUID) -> bool:
        return self.done.get(learner, 0) >= self.total


class UnitProgress:
    def __init__(self, curricula: CurriculumRepository, catalog: DeckCatalog) -> None:
        self._curricula = curricula
        self._catalog = catalog

    async def of(
        self, units: Iterable[models.ClassUnit], learners: list[uuid.UUID], viewer: User
    ) -> dict[uuid.UUID, ItemProgress]:
        """By item, those that can be finished: a note cannot, nor can lessons
        that are gone or without words.

        Homework is done when passed, a test when handed in, a word when
        answered right once, wherever that was."""
        items = [item for unit in units for item in unit.items]
        words: dict[uuid.UUID, set[str]] = {}
        for item in items:
            if item.kind == UnitItemKind.lessons.value and (found := await self._words(item, viewer)):
                words[item.id] = found
        known = await self._curricula.words_known(learners, set().union(*words.values()))
        passed = await self._curricula.homework_passed(
            learners, [item.assignment_id for item in items if item.assignment_id]
        )
        handed_in = await self._curricula.tests_handed_in(
            learners, [item.test_id for item in items if item.test_id]
        )

        progress: dict[uuid.UUID, ItemProgress] = {}
        for item in items:
            if item.id in words:
                wanted = words[item.id]
                counts = {learner: len(wanted & theirs) for learner, theirs in known.items()}
                progress[item.id] = ItemProgress(len(wanted), {one: n for one, n in counts.items() if n})
            elif item.assignment_id or item.test_id:
                by = passed.get(item.assignment_id) if item.assignment_id else handed_in.get(item.test_id)
                progress[item.id] = ItemProgress(1, dict.fromkeys(by or (), 1))
        return progress

    async def _words(self, item: models.ClassUnitItem, viewer: User) -> set[str]:
        if item.deck is None or item.deck.archived_at is not None:
            return set()
        deck = await self._catalog.resolve(public_id(item.deck), viewer.id)
        if deck is None:
            return set()
        return {
            str(ref_of(word))
            for entry in deck.entries
            for word in entry.vocab
            if item.lesson_keys is None or entry.lesson_of(word) in item.lesson_keys
        }
