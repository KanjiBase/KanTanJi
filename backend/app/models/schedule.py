"""What a learner knows, item by item."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class ItemState(BaseModel):
    """One item in one skill, after everything answered so far."""

    item: str
    skill: str
    #: Days until it is remembered with 90 % probability, and how hard it is
    #: for this learner, 1 to 10 (``app.services.fsrs``).
    stability: float
    difficulty: float
    last_reviewed_at: datetime
    reviews: int
    #: How many times it was forgotten after having been known.
    lapses: int


class Schedule(BaseModel):
    """Only what is known, never what is "due": how many items wait is nothing
    a learner is told, here or anywhere (PRINCIPLES.md, 9)."""

    states: list[ItemState]
    #: When a flash card was last rated.
    last_cards_at: datetime | None = None
