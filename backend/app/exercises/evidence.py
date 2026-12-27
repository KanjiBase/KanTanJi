"""How much an answer proves, from the form of the question it answered.

Whoever asked -- our own exercise, a game in the app, a third-party app --
reports the form; the rule decides what the answer counts for. A pick among few
options may be a lucky guess, so it counts for less; the asker cannot claim
more, because the form is fixed when the question is made.

The device runs the same rule (``frontend/src/exercises/shared/evidence.ts``);
both are held to ``data/evidence-fixtures.json``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.exercises.base import FULL_CREDIT, PARTIAL_CREDIT

Form = Literal["typed", "drawn", "choice", "rating"]
FORMS: tuple[Form, ...] = ("typed", "drawn", "choice", "rating")

#: From this many options a right pick counts fully: today's choice exercises.
FULL_CHOICES = 4
#: Below this many a right pick proves nothing for the schedule.
WEAK_CHOICES = 3


@dataclass(frozen=True)
class Evidence:
    #: The credit kept for the schedule and the payout.
    counts: float
    #: False: kept in statistics only, the schedule does not move.
    schedules: bool
    #: Paid flat and capped, like flash cards.
    self_graded: bool


def weigh(form: Form, credit: float, options: int = 0) -> Evidence:
    """What an answer of ``credit`` to a question of ``form`` counts for."""
    if form == "rating":
        return Evidence(credit, True, True)
    if form != "choice":
        return Evidence(credit, True, False)
    if options < 2:
        raise ValueError(f"a choice needs at least two options, not {options}")
    if credit <= 0 or options >= FULL_CHOICES:
        return Evidence(credit, True, False)
    if options >= WEAK_CHOICES:
        return Evidence(min(credit, PARTIAL_CREDIT), True, False)
    return Evidence(min(credit, FULL_CREDIT), False, True)
