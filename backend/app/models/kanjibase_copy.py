"""An own deck beside KanjiBase's of the same words."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class CopyUnit(BaseModel):
    """A deck of the order, and how many of its words the learner's deck has."""

    deck_id: str
    lesson: str | None
    words: int
    of: int
    #: Enough of it to be what the learner has been learning.
    suggested: bool


class CopyExtra(BaseModel):
    """A word the order does not have."""

    id: uuid.UUID
    surface: str
    reading: str
    #: Per language; under ``""`` when the deck does not say which it is in.
    meanings: dict[str, str]
    #: KanjiBase has it, though no deck of the order does.
    linked: bool


class CopyText(BaseModel):
    title: str
    reading: str
    meanings: dict[str, str]


class CopyDifference(BaseModel):
    kind: Literal["word", "kanji"]
    mine: CopyText
    theirs: CopyText


class CopyFound(BaseModel):
    #: The library deck that has the most of its words; without one, nothing can replace it.
    order: str | None = None
    total: int
    matched: int = 0
    #: KanjiBase has nearly all of it.
    fits: bool = False
    units: list[CopyUnit] = []
    extras: list[CopyExtra] = []
    differences: list[CopyDifference] = []


class CopyMove(BaseModel):
    word_ids: list[uuid.UUID] = Field(min_length=1, max_length=10_000)
    #: Another own imported deck; without one, a new deck called ``new_title``.
    to_deck: uuid.UUID | None = None
    new_title: str = Field(default="", max_length=128)


class CopyLink(BaseModel):
    word_id: uuid.UUID
    kb_entity_id: str = Field(max_length=36)


class CopyDecision(BaseModel):
    """Where each of the extra words goes. Every one has to be named."""

    move: list[CopyMove] = Field(default=[], max_length=50)
    link: list[CopyLink] = Field(default=[], max_length=2000)
    drop: list[uuid.UUID] = Field(default=[], max_length=10_000)


class CopyReplaced(BaseModel):
    #: The decks the extra words are in now.
    deck_ids: list[str]
