"""What an account has chosen in the app, kept the same on every device.

One entry per key, each with the moment it was changed on a device: the newest
change wins. ``focus`` is the class being studied for; ``today`` how big a set of
flash cards is; ``words`` the deck words are added to; ``bundles`` the exercise
each set on the Practise page is asked in; ``order`` the learning order
followed outside a class, and ``activeDecks`` the decks new words come from; ``practice:<scope>`` and
``progress:<scope>`` are what the Practise and My progress pages last had
chosen, for one class (its id) or for ``all`` of the learner's study;
``classDecks:<class>`` the learner's own decks they list under a class. Nobody
else is told of those: they are no part of what the class studies.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.models.word import KanjiBaseChoice

DeckId = Annotated[str, Field(max_length=128)]
_LessonKeys = Annotated[list[Annotated[str, Field(max_length=64)]], Field(max_length=200)]


class FocusChoice(BaseModel):
    #: ``None``: all my study, chosen on purpose.
    classroom_id: uuid.UUID | None


class DeckChoice(BaseModel):
    """The part of one deck last practised."""

    lessons: _LessonKeys | None = None
    tags: list[Annotated[str, Field(max_length=128)]] | None = Field(default=None, max_length=100)
    #: The lessons and the kanji the class covered when these were picked: once the teacher
    #: changes them, the class's apply again.
    class_lessons: list[Annotated[str, Field(max_length=64)]] | None = Field(default=None, max_length=3000)
    #: When it was last changed (ms), so a device drops the oldest first.
    at: int = 0


class PracticeChoice(BaseModel):
    mode: str | None = Field(default=None, max_length=32)
    deck_id: DeckId | None = None
    source: str | None = Field(default=None, max_length=16)
    options: dict[Annotated[str, Field(max_length=64)], bool] = Field(default_factory=dict, max_length=20)
    decks: dict[DeckId, DeckChoice] = Field(default_factory=dict, max_length=40)


class ProgressChoice(BaseModel):
    days: int = Field(ge=0, le=365)
    deck_id: DeckId | None = None
    lesson: str | None = Field(default=None, max_length=64)
    mode: str | None = Field(default=None, max_length=32)
    skill: str | None = Field(default=None, max_length=16)
    source: str | None = Field(default=None, max_length=16)
    tags: list[Annotated[str, Field(max_length=128)]] = Field(default_factory=list, max_length=20)
    #: A kind of mistake (``app.services.mistakes``).
    kind: str | None = Field(default=None, max_length=32)


class TodayChoice(BaseModel):
    size: Literal[5, 10, 20]


class BundleChoice(BaseModel):
    """The exercise a set is asked in; without one, the cards by turns."""

    mode: str | None = Field(default=None, max_length=32)
    options: dict[Annotated[str, Field(max_length=64)], bool] = Field(default_factory=dict, max_length=20)


class BundlesChoice(BaseModel):
    review: BundleChoice | None = None
    tricky: BundleChoice | None = None
    favourites: BundleChoice | None = None
    #: What My progress lists as going wrong.
    problems: BundleChoice | None = None


class WordsChoice(BaseModel):
    """Adding words: the deck used last, and whose text was taken where KanjiBase had the word."""

    deck_id: DeckId | None = None
    kb_choice: KanjiBaseChoice | None = None


class OrderChoice(BaseModel):
    """The deck whose lessons the learner goes through, in their order."""

    #: ``None``: no order, only decks of their own, chosen on purpose.
    deck_id: DeckId | None
    #: The kanji they start from; those before it count as known.
    start: str | None = Field(default=None, max_length=4)


class ActiveDeck(BaseModel):
    deck_id: DeckId
    #: The part of an order; ``None`` for a deck in one piece.
    lesson: str | None = Field(default=None, max_length=64)


class ActiveDecksChoice(BaseModel):
    """The decks new words come from."""

    decks: list[ActiveDeck] = Field(max_length=200)


class ClassDecksChoice(BaseModel):
    deck_ids: list[DeckId] = Field(max_length=50)


_GLOBAL: dict[str, type[BaseModel]] = {
    "focus": FocusChoice, "today": TodayChoice, "bundles": BundlesChoice, "words": WordsChoice,
    "order": OrderChoice, "activeDecks": ActiveDecksChoice,
}
_PER_SCOPE: dict[str, type[BaseModel]] = {
    "practice": PracticeChoice, "progress": ProgressChoice, "classDecks": ClassDecksChoice,
}


def check_preference(key: str, value: dict[str, Any]) -> dict[str, Any]:
    """The value as it is stored; ``ValueError`` for a key or value that is not one."""
    name, separator, scope = key.partition(":")
    if key in _GLOBAL:
        model = _GLOBAL[key]
    elif separator and name in _PER_SCOPE and _is_scope(scope):
        model = _PER_SCOPE[name]
    else:
        raise ValueError(f"Not a preference: {key!r}")
    return model.model_validate(value).model_dump(mode="json")


def _is_scope(scope: str) -> bool:
    if scope == "all":
        return True
    try:
        return str(uuid.UUID(scope)) == scope
    except ValueError:
        return False


class Preference(BaseModel):
    key: str
    value: dict[str, Any]
    changed_at: datetime
