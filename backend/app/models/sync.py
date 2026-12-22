"""Operations a device queues while offline, and what became of each.

Every operation carries an ``op_id`` the device generated when it queued it.
That id is the whole retry story: the server keeps a receipt per id, so sending
the same operation again is answered from the receipt and never applied twice.

These are domain types rather than request schemas because the sync service
works on them directly; the API schema only wraps them.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, model_validator

from app.models.classroom import SubmissionSummary
from app.models.garden import Ground, StreakOutcome

#: How many operations one request may carry. The device sends in batches.
MAX_OPERATIONS = 200


class _Operation(BaseModel):
    op_id: uuid.UUID
    #: When the device queued it. Informational; the server orders by arrival.
    created_at: datetime | None = None


# -- practice ---------------------------------------------------------------
class PracticeAnswer(BaseModel):
    """One answer, as raw as it was given — never a score.

    The server grades it again from the deck, so a device cannot award itself
    points, and an old client with a grading bug cannot mint bamboo.
    """

    vocab_id: str
    #: Word → meaning: the meaning the learner picked, as it was shown.
    chosen_meaning: str | None = Field(default=None, max_length=500)
    #: Word → reading: what the learner typed. Empty means "left unanswered".
    text: str | None = Field(default=None, max_length=200)
    #: Meaning → word: the word the learner picked, as it was written.
    chosen_word: str | None = Field(default=None, max_length=100)


class PracticeFinished(_Operation):
    kind: Literal["practice.finished"]
    deck_id: str
    mode: str
    #: Set when the session was an attempt at a piece of homework.
    assignment_id: str | None = None
    started_at: datetime | None = None
    #: When the device says the last answer was given. Used for the garden's
    #: care clock and for homework lateness, within the limits the service sets.
    completed_at: datetime
    #: Course decks: which lessons and which importance level the session drew
    #: from. Omitted by older clients, which means "the whole deck".
    lesson_keys: list[str] | None = Field(default=None, max_length=200)
    max_level: int | None = Field(default=None, ge=0, le=9)
    #: Only words with one of these tags. Omitted by older clients: any word.
    labels: list[str] | None = Field(default=None, max_length=100)
    #: The language the meanings were shown in (word <-> meaning). Omitted by
    #: older clients, which means the library's primary language.
    meaning_language: str | None = Field(default=None, max_length=16)
    #: Meaning → word, written, with kanji asked for: a word written with kanji
    #: counted only typed with them. Omitted by older clients: kana is enough.
    require_kanji: bool = False
    answers: list[PracticeAnswer] = Field(min_length=1, max_length=100)
    #: The device's offset from UTC when it finished, in minutes (+60 for
    #: Prague in winter), so the streak counts the learner's own day. Omitted
    #: by older clients, which means the UTC day.
    utc_offset_minutes: int | None = Field(default=None, ge=-14 * 60, le=14 * 60)


# -- garden -----------------------------------------------------------------
class ItemRef(BaseModel):
    """Names a garden item by its server id or, if it was placed offline, by
    the id the device gave it. Exactly one of the two."""

    id: int | None = None
    client_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def exactly_one(self) -> "ItemRef":
        if (self.id is None) == (self.client_id is None):
            raise ValueError("Name the item by id or by client_id, not both or neither.")
        return self

    @property
    def key(self) -> int | uuid.UUID:
        return self.client_id if self.client_id is not None else self.id  # type: ignore[return-value]


class GardenPlace(_Operation):
    kind: Literal["garden.place"]
    client_item_id: uuid.UUID
    plant_id: str
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    scale: float | None = Field(default=None, gt=0.0)
    #: Placed from the inventory, for free, rather than bought.
    from_inventory: bool = False


class GardenUpdate(_Operation):
    kind: Literal["garden.update"]
    item: ItemRef
    x: float | None = Field(default=None, ge=0.0, le=1.0)
    y: float | None = Field(default=None, ge=0.0, le=1.0)
    scale: float | None = Field(default=None, gt=0.0)
    bring_to_front: bool = False
    send_to_back: bool = False


class GardenRemove(_Operation):
    kind: Literal["garden.remove"]
    item: ItemRef


class GardenGround(_Operation):
    kind: Literal["garden.ground"]
    ground: Ground


class GardenClear(_Operation):
    kind: Literal["garden.clear"]


SyncOperation = Annotated[
    Union[PracticeFinished, GardenPlace, GardenUpdate, GardenRemove, GardenGround, GardenClear],
    Field(discriminator="kind"),
]


# -- outcome ----------------------------------------------------------------
class OperationResult(BaseModel):
    op_id: str
    kind: str
    #: ``applied``: done. ``rejected``: will never be done; drop it and tell the
    #: user why. Either way the device removes it from its queue.
    status: Literal["applied", "rejected"]
    #: True when this answer came from a receipt — the operation had already
    #: arrived in an earlier request.
    replayed: bool = False
    reason: str | None = None
    bamboo_awarded: int = 0
    score: float | None = None
    max_score: float | None = None
    submission: SubmissionSummary | None = None
    #: A practice that counted towards the streak: what it did to its day.
    streak: StreakOutcome | None = None
    #: The id of the chest this practice gave (``data/chests.json``,
    #: ``for_practice``), or null when it gave none.
    chest_awarded: str | None = None
