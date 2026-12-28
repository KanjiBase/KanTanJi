"""A game session on the external API, as it is stored: with its answer keys.

Nothing here is sent as it is; ``app.schemas.game`` is what a game sees.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.services.practice_queue import Mix, Standing

#: How a game asks. ``choice``: pick one of the options it was given; ``typed``:
#: type the answer. Others (drawn, rated) are played inside the app only, for now.
GameForm = Literal["choice", "typed"]
GameSkill = Literal["meaning", "reading", "recall"]


class DealtItem(BaseModel):
    item: str
    standing: Standing
    deck_id: str
    vocab_id: str


class OptionKey(BaseModel):
    id: str
    text: str


class GivenAnswer(BaseModel):
    option_id: str | None = None
    text: str | None = None
    #: How well it was answered, and what that counts for (``app.exercises.evidence``).
    credit: float
    counts: float
    moves_schedule: bool
    #: Paid flat, like a flash card, instead of by the combo.
    flat: bool
    compared_with: str | None = None
    ms: int | None = None


class IssuedQuestion(BaseModel):
    id: str
    item: str
    deck_id: str
    vocab_id: str
    exercise: str
    form: GameForm
    options: list[OptionKey] = []
    correct_option_id: str | None = None
    answer: GivenAnswer | None = None


class GameState(BaseModel):
    language: str | None
    utc_offset_minutes: int
    skills: list[GameSkill]
    forms: list[GameForm]
    mix: Mix
    lesson_keys: list[str] | None = None
    items: list[DealtItem]
    questions: list[IssuedQuestion] = []
