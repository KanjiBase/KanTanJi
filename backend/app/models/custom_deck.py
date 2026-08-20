"""A deck assembled by a learner out of an existing deck.

A custom deck stores *references*, not copies: the kanji whose whole vocabulary
should be included, plus individual vocabulary items. The two sets are unioned
when the deck is materialised, so "all of 日 plus these three words from 月"
is a single deck.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field

#: Marks a deck id as user-created, so it can never collide with a deck file name.
CUSTOM_DECK_PREFIX = "cd_"


def new_custom_deck_id() -> str:
    return f"{CUSTOM_DECK_PREFIX}{uuid.uuid4().hex[:12]}"


def is_custom_deck_id(deck_id: str) -> bool:
    return deck_id.startswith(CUSTOM_DECK_PREFIX)


class CustomDeck(BaseModel):
    id: str = Field(default_factory=new_custom_deck_id)
    owner_id: str
    title: str
    #: The deck these selections point into.
    source_deck_id: str
    #: Kanji whose entire vocabulary is included.
    kanji: list[str] = []
    #: Individually picked vocabulary items, by ``VocabItem.id``.
    vocab_ids: list[str] = []
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def touch(self) -> None:
        self.updated_at = datetime.now(timezone.utc)
