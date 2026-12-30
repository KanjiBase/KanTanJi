"""What a game sends and sees on the external API (``/api/ext/v1``).

No response carries an answer key: a session names its items only, a
question its prompt and options, and the solution comes with the answer.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.game import MAX_DECKS, GameForm, GameSkill, ItemTraits
from app.models.personal_token import Scope
from app.schemas.quiz import OptionPublic, QuestionPrompt
from app.services.practice_queue import Mix, Standing

_Lesson = Field(max_length=64)


class Me(BaseModel):
    display_name: str
    #: What the caller may do: a personal token's scopes, or all of them for
    #: the app's own sign-in.
    scopes: list[Scope]
    #: The app a personal token was made for; ``None`` for the app's own sign-in.
    app: str | None


class Currency(BaseModel):
    id: str
    name: str
    #: What games may pay of it in a day, all together.
    daily_limit: int
    #: Whether it can be sold back. Never, for now.
    sellable: bool = False


class Amount(BaseModel):
    currency: str
    amount: int


class Wallet(BaseModel):
    balances: list[Amount]


class GameDeck(BaseModel):
    id: str
    title: str


class SessionStart(BaseModel):
    #: The game's name, for the app's own sign-in; a personal token says its own.
    app: str | None = Field(default=None, max_length=32)
    #: ``None``: the decks practised most recently (``game_service.decks_to_deal``).
    deck_ids: list[str] | None = Field(default=None, min_length=1, max_length=MAX_DECKS)
    lesson_keys: list[str] | None = Field(default=None, max_length=200)
    size: int = Field(default=10, ge=1, le=30)
    skills: list[GameSkill] = Field(default=["meaning"], min_length=1, max_length=3)
    forms: list[GameForm] = Field(default=["choice"], min_length=1, max_length=2)
    mix: Mix = "mixed"
    language: str | None = Field(default=None, max_length=8)


class SessionItem(BaseModel):
    item: str
    standing: Standing
    traits: ItemTraits | None


class HintRequest(BaseModel):
    item: str = Field(max_length=100)


class Hint(BaseModel):
    item: str
    surface: str
    reading: str
    meaning: str


class SessionStarted(BaseModel):
    session_id: str
    expires_at: datetime
    items: list[SessionItem]


class QuestionRequest(BaseModel):
    item: str = Field(max_length=100)
    skill: GameSkill
    form: GameForm
    #: How many options a choice offers; it may get fewer when the deck is small.
    options: int = Field(default=4, ge=2, le=8)


class GameQuestion(BaseModel):
    question_id: str
    item: str
    skill: GameSkill
    form: GameForm
    prompt: QuestionPrompt
    options: list[OptionPublic]
    typed_input: Literal["kana", "text"]


class AnswerRequest(BaseModel):
    question_id: str = Field(max_length=64)
    option_id: str | None = Field(default=None, max_length=64)
    text: str | None = Field(default=None, max_length=200)
    #: How long the player took, for the statistics.
    ms: int | None = Field(default=None, ge=0, le=3_600_000)


class Solution(BaseModel):
    surface: str
    reading: str
    meaning: str
    correct_option_id: str | None


class AnswerResult(BaseModel):
    question_id: str
    #: How well it was answered: 1, 0.5 or 0.
    credit: float
    #: What it counts for, from the form of the question (fewer options, less).
    counts: float
    moves_schedule: bool
    solution: Solution


class ItemProgress(BaseModel):
    item: str
    skill: str
    standing: Standing


class SessionFinished(BaseModel):
    rewards: list[Amount]
    balances: list[Amount]
    #: Today's game bamboo is used up: this paid less than it earned, or nothing.
    capped: bool
    progress: list[ItemProgress]
