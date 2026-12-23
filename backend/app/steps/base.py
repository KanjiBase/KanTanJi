"""What a kind of step has to say about itself.

A step is one thing to do or look at: in a unit of a class, in homework or in a
test, where it is called a part. Each kind is a module of this package and a line in ``registry.py``, with its twin in
``frontend/src/steps/``; nothing else may branch on a step's kind.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, ValidationError

from app.db import models
from app.models.deck import Deck
from app.models.user import User
from app.repositories.deck_repository import DeckRepository, public_id
from app.schemas.curriculum import StepInput
from app.services.deck_catalog import DeckCatalog

if TYPE_CHECKING:  # they ask the kinds
    from app.models.classroom import ResultsShown
    from app.repositories.assessment_repository import AssessmentRepository
    from app.repositories.class_file_repository import ClassFileRepository
    from app.repositories.curriculum_repository import CurriculumRepository
    from app.services.homework_results import HomeworkResults


class StepError(Exception):
    """A step that cannot be as it was given."""


class NoSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")


S = TypeVar("S", bound=BaseModel)
Where = Literal["unit", "homework", "test"]


@dataclass
class Place:
    """Where a step goes, and what it is checked against."""

    teacher_id: uuid.UUID
    #: The unit's class, or those the homework or test is set for.
    rooms: list[models.Classroom]
    decks: DeckRepository
    assessments: AssessmentRepository
    files: ClassFileRepository
    #: Decks the class has already: one no longer offered may stay.
    kept_decks: frozenset[uuid.UUID] = frozenset()
    where: Where = "unit"

    @property
    def room(self) -> models.Classroom:
        """The class of a unit."""
        [room] = self.rooms
        return room


@dataclass
class Records:
    """Where to look up what learners have done."""

    curricula: CurriculumRepository
    homework: HomeworkResults
    catalog: DeckCatalog
    #: Who is asking: decks are read as they see them.
    viewer: User
    _decks: dict[uuid.UUID, Deck | None] = field(default_factory=dict)

    async def deck(self, row: models.Deck | None) -> Deck | None:
        """``None`` for one that is gone, has left the catalogue or cannot be seen."""
        if row is None:
            return None
        if row.id not in self._decks:
            self._decks[row.id] = (
                None if row.archived_at else await self.catalog.resolve(public_id(row), self.viewer.id)
            )
        return self._decks[row.id]


@dataclass
class StepProgress:
    #: Words of an exercise; one for homework or a test.
    total: int
    #: How many of them each learner has done. Nobody with none is listed.
    done: dict[uuid.UUID, int]
    #: Of an exercise: its words (``ref_of``) with their rows, and which of them
    #: each learner has answered right.
    words: dict[str, str] = field(default_factory=dict)
    right: dict[uuid.UUID, set[str]] = field(default_factory=dict)
    #: Who has handed it in, passed or not; ``None`` where that is the same as
    #: having done it.
    handed_in_by: set[uuid.UUID] | None = None

    def handed_in(self, learner: uuid.UUID) -> bool:
        return self.finished(learner) if self.handed_in_by is None else learner in self.handed_in_by

    def finished(self, learner: uuid.UUID) -> bool:
        return self.done.get(learner, 0) >= self.total

    def left(self, learner: uuid.UUID) -> list[str] | None:
        """The rows of the words still to get right; ``None`` for what has none."""
        if not self.words:
            return None
        right = self.right.get(learner, set())
        return [row for ref, row in self.words.items() if ref not in right]


class StepKind(ABC, Generic[S]):
    key: ClassVar[str]
    Settings: ClassVar[type[BaseModel]] = NoSettings
    places: ClassVar[frozenset[Where]] = frozenset({"unit", "homework", "test"})
    #: In homework: handed in with a score, each time as an attempt.
    graded: ClassVar[bool] = False
    #: Has questions of its own (``Step.questions``).
    asks: ClassVar[bool] = False

    def settings_of(self, step: models.Step) -> S:
        return self.Settings.model_validate(step.settings)  # type: ignore[return-value]

    def checked_settings(self, given: Mapping[str, Any]) -> dict[str, Any]:
        """As they are stored: only what was chosen."""
        try:
            settings = self.Settings.model_validate(given)
        except ValidationError as exc:
            raise StepError(exc.errors()[0]["msg"].removeprefix("Value error, ")) from exc
        return settings.model_dump(mode="json", exclude_defaults=True)

    @abstractmethod
    async def columns(self, given: StepInput, place: Place) -> dict[str, Any]:
        """The columns of a step as its teacher gave it, or ``StepError``."""

    def shown(self, step: models.Step) -> dict[str, Any]:
        """What readers get besides the settings (fields of ``curriculum.Step``)."""
        return {"title": step.title}

    def can_be_done(self, step: models.Step) -> bool:
        """Whether anything can wait for it."""
        return True

    def gone(self, step: models.Step) -> str | None:
        """Why it can no longer be done, once what it refers to was deleted."""
        return None

    def rules(self, step: models.Step) -> tuple[ResultsShown, int | None] | None:
        """Of what is handed in as a paper: when its answers are shown, and how
        many times it may be handed in."""
        return None

    async def progress(
        self, steps: Sequence[models.Step], learners: list[uuid.UUID], records: Records
    ) -> dict[uuid.UUID, StepProgress]:
        """By step, for those that can be finished."""
        return {}

    def copied(self, step: models.Step, copies: Mapping[uuid.UUID, uuid.UUID]) -> dict[str, Any]:
        """The columns of its copy in another class; ``copies`` is old id to
        new, of homework, tests and files."""
        return {"title": step.title, "settings": step.settings}

    async def duplicated(self, step: models.Step, place: Place) -> dict[str, Any]:
        """The columns of a second one like it in the same class."""
        return self.copied(step, {})


def one_each(
    by: Mapping[uuid.UUID, Iterable[uuid.UUID]],
    work: uuid.UUID,
    handed_in: Mapping[uuid.UUID, set[uuid.UUID]] | None = None,
) -> StepProgress:
    """Progress of what is done as a whole: by whom."""
    return StepProgress(
        1, dict.fromkeys(by.get(work, ()), 1), handed_in_by=None if handed_in is None else handed_in.get(work, set())
    )
