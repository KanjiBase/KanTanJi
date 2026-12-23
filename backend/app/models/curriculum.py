"""A class's curriculum: units in order, each opening at its own time.

Whether a unit is open is worked out whenever it is asked, never stored, so
nothing has to run when the time comes.
"""

from __future__ import annotations

import enum
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Protocol, TypeVar

from pydantic import BaseModel


class Opening(str, enum.Enum):
    now = "now"
    #: At ``opens_at``.
    at = "at"
    #: Not scheduled yet: closed until the teacher says when.
    later = "later"


class UnitItemKind(str, enum.Enum):
    lessons = "lessons"
    homework = "homework"
    test = "test"
    note = "note"


class UnitItem(BaseModel):
    id: str
    kind: UnitItemKind
    #: The deck's, the homework's or the test's; a note's own, possibly empty.
    title: str = ""
    #: lessons. ``lesson_keys`` ``None``: the whole deck.
    titles: dict[str, str] = {}
    deck_id: str | None = None
    lesson_keys: list[str] | None = None
    available: bool = True
    #: homework, test
    assignment_id: str | None = None
    test_id: str | None = None
    due_at: datetime | None = None
    #: For a student: how much of it they have done, of its words, or of 1 for
    #: homework and a test. None where nothing can be done.
    done: int | None = None
    total: int | None = None
    #: note
    text: str = ""
    url: str | None = None


class ClassUnit(BaseModel):
    id: str
    title: str
    opening: Opening
    opens_at: datetime | None = None
    is_open: bool
    #: The unit the class is at (``current_unit``).
    is_current: bool = False
    #: For a teacher: how many students have done all of it. None until it
    #: opens, and when nothing in it can be done.
    finished_count: int | None = None
    #: Empty for a student until the unit opens.
    items: list[UnitItem] = []


class Curriculum(BaseModel):
    classroom_id: str
    units: list[ClassUnit] = []
    #: When the next unit opens, for a page left open to read it again.
    next_opening_at: datetime | None = None


class Opens(Protocol):
    opening: str
    opens_at: datetime | None


U = TypeVar("U", bound=Opens)


def is_open(unit: Opens, moment: datetime) -> bool:
    if unit.opening == Opening.at.value:
        return unit.opens_at is not None and unit.opens_at <= moment
    return unit.opening == Opening.now.value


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


def next_opening(units: Iterable[Opens], moment: datetime) -> datetime | None:
    return min(
        (unit.opens_at for unit in units if unit.opening == Opening.at.value and not is_open(unit, moment)),
        default=None,
    )


def merged_lessons(parts: Iterable[list[str] | None]) -> list[str] | None:
    """The lessons several units cover of one deck; ``None`` is the whole deck."""
    merged: list[str] = []
    for keys in parts:
        if keys is None:
            return None
        merged += [key for key in keys if key not in merged]
    return merged
