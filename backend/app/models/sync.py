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
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, Field, field_validator, model_validator

from app.exercises import items
from app.models.classroom import SubmissionSummary
from app.models.garden import Ground, StreakOutcome
from app.models.preference import check_preference
from app.models.preference import MAX_SET
from app.models.selection import WordSelection
from app.models.word import KanjiBaseChoice
from app.services.fsrs import Rating

#: How many operations one request may carry. The device sends in batches.
MAX_OPERATIONS = 200

#: How many decks one practice may draw from: each is loaded to grade it.
MAX_DECKS = 20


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

    #: The deck's row for the word. Left out by a client that knows only the item.
    vocab_id: str | None = None
    #: What was asked, named the same in every deck (``app.exercises.items``).
    item: str | None = Field(default=None, max_length=100)
    #: Which of the session's decks and exercises it belongs to. Left out when
    #: the session has one: then they are the operation's.
    deck_id: str | None = None
    mode: str | None = Field(default=None, max_length=32)
    #: Word → meaning: the meaning the learner picked, as it was shown.
    chosen_meaning: str | None = Field(default=None, max_length=500)
    #: Word → reading: what the learner typed. Empty means "left unanswered".
    text: str | None = Field(default=None, max_length=200)
    #: Meaning → word: the word the learner picked, as it was written.
    chosen_word: str | None = Field(default=None, max_length=100)
    #: Flash cards: how well the learner says they knew it.
    rating: Rating | None = None
    #: A game's choice: how many options it offered, which decides what a right
    #: pick counts for (``app.exercises.evidence``). Read only for ``game``.
    options: int | None = Field(default=None, ge=2, le=8)
    #: A game showed this word before asking it (a hint), so a right answer
    #: counts at most half (``game_service.after_hint``). Read only for ``game``.
    hinted: bool = False


class PracticeDeck(WordSelection):
    """A deck a session drew from, and which part of it."""

    deck_id: str


class PracticeFinished(_Operation, WordSelection):
    """A finished session, of one deck and exercise or of several.

    A session of one may name them once, on the operation, with the part of the
    deck beside them. Validation turns that into the general form: ``decks``
    lists every deck, every answer names its own deck and exercise, ``options``
    holds every switch. Nothing past it reads the short form.
    """

    kind: Literal["practice.finished"]
    deck_id: str | None = None
    mode: str | None = None
    decks: list[PracticeDeck] = Field(default_factory=list, max_length=MAX_DECKS)
    #: The exercises' switches that were on (``Exercise.options``).
    options: dict[str, bool] = Field(default_factory=dict, max_length=20)
    #: Set when the session was an attempt at a piece of homework.
    assignment_id: str | None = None
    #: The game it was played in, on the device (``frontend/src/games``): paid
    #: and recorded as games are, not as practice.
    game: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,31}$")
    #: The part of it. Left out by clients from before there were parts, whose
    #: homework has one.
    step_id: str | None = None
    started_at: datetime | None = None
    #: When the device says the last answer was given. Used for the garden's
    #: care clock and for homework lateness, within the limits the service sets.
    completed_at: datetime
    #: The language the meanings were shown in (word <-> meaning). Omitted by
    #: older clients, which means the library's primary language.
    meaning_language: str | None = Field(default=None, max_length=16)
    #: How clients from before ``options`` sent its one switch.
    require_kanji: bool = False
    answers: list[PracticeAnswer] = Field(min_length=1, max_length=MAX_SET)
    #: The device's offset from UTC when it finished, in minutes (+60 for
    #: Prague in winter), so the streak counts the learner's own day. Omitted
    #: by older clients, which means the UTC day.
    utc_offset_minutes: int | None = Field(default=None, ge=-14 * 60, le=14 * 60)

    @model_validator(mode="after")
    def in_general_form(self) -> "PracticeFinished":
        if not self.decks:
            if self.deck_id is None:
                raise ValueError("Name the deck, or list the decks.")
            self.decks = [
                PracticeDeck(deck_id=self.deck_id, **self.model_dump(include=set(WordSelection.model_fields)))
            ]
        for answer in self.answers:
            answer.deck_id = answer.deck_id or self.deck_id
            answer.mode = answer.mode or self.mode
            if answer.deck_id is None or answer.mode is None:
                raise ValueError("An answer names no deck or no exercise.")
            if answer.vocab_id is None and answer.item is None:
                raise ValueError("An answer names no word.")
        if self.require_kanji:
            self.options = {**self.options, "require_kanji": True}
        return self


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


# -- preferences --------------------------------------------------------------
class PreferenceSet(_Operation):
    """The learner chose something the app remembers on every device."""

    kind: Literal["preference.set"]
    key: str = Field(max_length=64)
    value: dict[str, Any]
    #: When it was chosen, by the device's clock: the newest change wins.
    changed_at: datetime

    @model_validator(mode="after")
    def of_its_key(self) -> "PreferenceSet":
        self.value = check_preference(self.key, self.value)
        return self


# -- favourites ---------------------------------------------------------------
class FavouriteSet(_Operation):
    """The learner starred a word or kanji, or took the star off."""

    kind: Literal["favourite.set"]
    #: As an answer names it (``app.exercises.items``).
    item: str = Field(max_length=100)
    starred: bool
    #: When, by the device's clock: the newest change of each item wins.
    changed_at: datetime

    @field_validator("item")
    @classmethod
    def names_an_item(cls, value: str) -> str:
        return str(items.ItemRef.parse(value))


# -- words ------------------------------------------------------------------------
class WordAdd(_Operation):
    """The learner added a word to a deck of their own."""

    kind: Literal["word.add"]
    deck_id: uuid.UUID
    #: The deck is made with this title if there is none with that id yet. Every word
    #: queued for a new deck says so, as any of them may be the first to arrive.
    new_deck_title: str | None = Field(default=None, max_length=128)
    #: With furigana markup: ``食<た>べる``.
    tango: str = Field(max_length=300)
    meaning: str = Field(max_length=500)
    language: str = Field(pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
    #: The KanjiBase word it is, and whose text the deck gets.
    kb_entity_id: str | None = Field(default=None, max_length=36)
    kb_choice: KanjiBaseChoice = "replace"
    #: Suggest it to KanjiBase, if it is not there.
    propose: bool = False


# -- classes --------------------------------------------------------------------
class StepMarked(_Operation):
    """The student is done with a step that is only looked at, or not after all."""

    kind: Literal["step.marked"]
    step_id: uuid.UUID
    done: bool


SyncOperation = Annotated[
    Union[
        PracticeFinished, GardenPlace, GardenUpdate, GardenRemove, GardenGround, GardenClear, PreferenceSet,
        FavouriteSet, WordAdd, StepMarked,
    ],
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
