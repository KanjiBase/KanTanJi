"""How well a learner knows one thing, and how that changes with each answer.

FSRS-6 (https://github.com/open-spaced-repetition), the algorithm Anki offers,
with its default parameters. ``stability`` is the number of days after which it
is remembered with 90 % probability, ``difficulty`` runs from 1 to 10. Time
counts in whole days; there are no learning steps and no random spread, because
nothing here is ever due on a date: the device picks what is most useful now
(``frontend/src/lib/today.ts``).

The device runs the same formulas (``frontend/src/offline/fsrs.ts``). Both are
held to ``data/schedule-fixtures.json``, made with the reference
implementation, py-fsrs (MIT licence).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from app.exercises.base import FULL_CREDIT, PARTIAL_CREDIT

#: Changing the parameters or formulas: raise it, and every learner's schedule
#: is worked out again from their answers (``ScheduleService``).
VERSION = 1

W = (
    0.212, 1.2931, 2.3065, 8.2956, 6.4133, 0.8334, 3.0194, 0.001, 1.8722, 0.1666, 0.796,
    1.4835, 0.0614, 0.2629, 1.6483, 0.6014, 1.8729, 0.5425, 0.0912, 0.0658, 0.1542,
)
RETENTION = 0.9
MAX_INTERVAL = 36500
_DECAY = -W[20]
_FACTOR = 0.9 ** (1 / _DECAY) - 1
_MIN_STABILITY = 0.001

Rating = Literal["again", "hard", "good"]
_GRADE: dict[Rating, int] = {"again": 1, "hard": 2, "good": 3}
_EASY = 4


@dataclass(frozen=True)
class Memory:
    stability: float
    difficulty: float


#: What each rating is worth.
CREDIT: dict[Rating, float] = {"again": 0.0, "hard": PARTIAL_CREDIT, "good": FULL_CREDIT}


def rating_of(credit: float) -> Rating:
    """Right, one character off (or *Almost*), wrong."""
    return "good" if credit >= FULL_CREDIT else "hard" if credit > 0 else "again"


def retrievability(memory: Memory, days: float) -> float:
    """How likely it is to be remembered after ``days``."""
    return (1 + _FACTOR * max(0, math.floor(days)) / memory.stability) ** _DECAY


def interval(memory: Memory) -> int:
    """Whole days until it is remembered with a probability of ``RETENTION``."""
    days = memory.stability / _FACTOR * (RETENTION ** (1 / _DECAY) - 1)
    return min(max(round(days), 1), MAX_INTERVAL)


def review(memory: Memory | None, rating: Rating, days: float) -> Memory:
    """``memory`` after an answer ``days`` after the last one; ``None``: the first."""
    grade = _GRADE[rating]
    if memory is None:
        return Memory(max(W[grade - 1], _MIN_STABILITY), _clamp(_first_difficulty(grade)))
    if days < 1:
        stability = _same_day(memory.stability, grade)
    elif rating == "again":
        stability = _forgotten(memory, retrievability(memory, days))
    else:
        stability = _remembered(memory, retrievability(memory, days), grade)
    return Memory(max(stability, _MIN_STABILITY), _next_difficulty(memory.difficulty, grade))


def _first_difficulty(grade: int) -> float:
    return W[4] - math.exp(W[5] * (grade - 1)) + 1


def _next_difficulty(difficulty: float, grade: int) -> float:
    damped = difficulty + (10 - difficulty) * -(W[6] * (grade - 3)) / 9
    return _clamp(W[7] * _first_difficulty(_EASY) + (1 - W[7]) * damped)


def _same_day(stability: float, grade: int) -> float:
    growth = math.exp(W[17] * (grade - 3 + W[18])) * stability ** -W[19]
    return stability * (growth if grade < _GRADE["hard"] else max(growth, 1.0))


def _remembered(memory: Memory, recall: float, grade: int) -> float:
    return memory.stability * (
        1
        + math.exp(W[8])
        * (11 - memory.difficulty)
        * memory.stability ** -W[9]
        * (math.exp((1 - recall) * W[10]) - 1)
        * (W[15] if grade == _GRADE["hard"] else 1)
    )


def _forgotten(memory: Memory, recall: float) -> float:
    long_term = (
        W[11]
        * memory.difficulty ** -W[12]
        * ((memory.stability + 1) ** W[13] - 1)
        * math.exp((1 - recall) * W[14])
    )
    return min(long_term, memory.stability / math.exp(W[17] * W[18]))


def _clamp(difficulty: float) -> float:
    return min(max(difficulty, 1.0), 10.0)
