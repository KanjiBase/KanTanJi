"""A class's curriculum: units in order, each opening at its own time.

Whether a unit is open is worked out whenever it is asked, never stored, so
nothing has to run when the time comes.
"""

from __future__ import annotations

import enum
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from app.models.class_file import FileOfStep
from app.models.selection import WordSelection


class Opening(str, enum.Enum):
    now = "now"
    #: At ``opens_at``.
    at = "at"
    #: Not scheduled yet: closed until the teacher says when.
    later = "later"


class Condition(BaseModel):
    """What has to be done before a unit or a step opens to a student: one
    earlier unit, or one earlier step."""

    unit_id: str | None = None
    step_id: str | None = None
    #: Handing it in is enough, passed or not.
    handed_in: bool = False
    #: What is waited for: its title, and of a step without one its kind.
    title: str = ""
    kind: str | None = None
    #: For a student: whether they have done it.
    met: bool | None = None


class Step(BaseModel):
    """One thing to do or look at in a unit (``app.steps``)."""

    id: str
    kind: str
    #: The homework's or the test's; else its own, possibly empty.
    title: str = ""
    #: What was chosen in it, by kind (the kind's ``Settings``).
    settings: dict[str, Any] = {}
    #: False for a student while it waits for a date or for something to be
    #: done; they then get its title and why, not what is in it.
    is_open: bool = True
    opens_at: datetime | None = None
    after: list[Condition] = []
    #: For a teacher: how many students the conditions hold back.
    held_count: int | None = None
    #: exercise
    deck_id: str | None = None
    deck_title: str = ""
    #: A course's name per language, where it has one.
    deck_titles: dict[str, str] = {}
    #: False for a course that has left the catalogue.
    available: bool = True
    #: file
    file: FileOfStep | None = None
    #: homework, test
    assignment_id: str | None = None
    test_id: str | None = None
    due_at: datetime | None = None
    #: For a student: how much of it they have done, of its words, or of 1 for
    #: homework and a test. None where nothing can be done.
    done: int | None = None
    total: int | None = None
    #: For a student, of an exercise: the words still to get right.
    left: list[str] | None = None
    #: A later unit waits for it: done, it opens the next part of the plan.
    checkpoint: bool = False


class ClassUnit(BaseModel):
    id: str
    title: str
    opening: Opening
    opens_at: datetime | None = None
    is_open: bool
    after: list[Condition] = []
    #: For a teacher: how many students the conditions hold back.
    held_count: int | None = None
    #: The unit the class is at (``current_unit``).
    is_current: bool = False
    #: For a student: before the unit they start at, so known without doing it.
    before_start: bool = False
    #: For a teacher: how many students have done all of it. None until it
    #: opens, and when nothing in it can be done.
    finished_count: int | None = None
    #: The kanji it is about; ``None``: not said, and for a student not until
    #: it opens.
    characters: list[str] | None = None
    #: Empty for a student until the unit opens.
    items: list[Step] = []


class Curriculum(BaseModel):
    classroom_id: str
    units: list[ClassUnit] = []
    #: When the next unit opens, for a page left open to read it again.
    next_opening_at: datetime | None = None
    #: For its teacher: the kanji of the class's range that no unit is about.
    unplanned: list[str] = []


class Opens(Protocol):
    opening: str
    opens_at: datetime | None


class Dated(Protocol):
    opens_at: datetime | None


U = TypeVar("U", bound=Opens)


def is_open(unit: Opens, moment: datetime) -> bool:
    if unit.opening == Opening.at.value:
        return unit.opens_at is not None and unit.opens_at <= moment
    return unit.opening == Opening.now.value


@dataclass
class Opened:
    """The units and steps open to somebody, by id."""

    units: set[uuid.UUID] = field(default_factory=set)
    steps: set[uuid.UUID] = field(default_factory=set)
    #: Of those units, the ones before where they start: done, without doing them.
    skipped: set[uuid.UUID] = field(default_factory=set)


def opened(units: Iterable[Any], moment: datetime, met: Callable[[Any], bool] = lambda condition: True) -> Opened:
    """What of these units is open, ``met`` saying which conditions are; by the
    dates alone without it."""
    result = Opened()
    for unit in units:
        if not is_open(unit, moment) or not all(map(met, unit.conditions)):
            continue
        result.units.add(unit.id)
        result.steps.update(
            step.id
            for step in unit.steps
            if (step.opens_at is None or step.opens_at <= moment) and all(map(met, step.conditions))
        )
    return result


def current_unit(units: Sequence[U], moment: datetime) -> U | None:
    """Where a class is, of its units in order: the one whose date came last.
    Units open from the start say nothing about that, so without a date it is
    the first of them."""
    opened = [unit for unit in units if is_open(unit, moment)]
    dated = [unit for unit in opened if unit.opening == Opening.at.value]
    if not dated:
        return opened[0] if opened else None
    latest = max(unit.opens_at for unit in dated)
    return [unit for unit in dated if unit.opens_at == latest][-1]


def next_opening(parts: Iterable[Dated], moment: datetime) -> datetime | None:
    return min((part.opens_at for part in parts if part.opens_at and part.opens_at > moment), default=None)


def merged_parts(parts: Iterable[WordSelection]) -> tuple[list[str] | None, list[str] | None]:
    """The lessons, and the characters besides, that several steps cover of
    one deck; both ``None`` is the whole deck."""
    lessons: dict[str, None] = {}
    characters: dict[str, None] = {}
    for part in parts:
        if part.characters:
            characters.update(dict.fromkeys(part.characters))
        elif part.lesson_keys:
            lessons.update(dict.fromkeys(part.lesson_keys))
        else:
            return None, None
    return list(lessons) or None, list(characters) or None
