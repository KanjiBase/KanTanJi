"""What an account has chosen in the app, kept the same on every device.

One entry per key, each with the moment it was changed on a device: the newest
change wins. ``focus`` is the class being studied for; ``today`` how big a set of
flash cards is; ``words`` the deck words are added to; ``bundles`` the exercise
each set on the Practise page is asked in; ``setups`` the practices saved under a name; ``order`` the learning order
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


class FocusChoice(BaseModel):
    #: ``None``: all my study, chosen on purpose.
    classroom_id: uuid.UUID | None


#: As many answers as one practice may have (``PracticeFinished``).
MAX_SET = 200
SetSize = Annotated[int, Field(ge=1, le=MAX_SET)]
_Switches = Annotated[dict[Annotated[str, Field(max_length=64)], bool], Field(max_length=20)]


class DeckPart(BaseModel):
    """A deck as the learner sees it: a part of an order, or a deck in one piece."""

    deck_id: DeckId
    #: The part of an order; ``None`` for a deck in one piece.
    lesson: str | None = Field(default=None, max_length=64)


class PracticeSetup(BaseModel):
    """What a practice put together by hand asks."""

    exercises: list[Annotated[str, Field(max_length=32)]] = Field(min_length=1, max_length=20)
    #: The decks being learned, or what the class is at, as they are when it starts; or these.
    #: Or a kind of word instead of decks: those known, all of one's own, all of KanjiBase's.
    decks: Literal["active", "class", "known", "mine", "kanjibase"] | Annotated[list[DeckPart], Field(max_length=200)]
    labels: list[Annotated[str, Field(max_length=128)]] = Field(default_factory=list, max_length=100)
    #: Only words whose every kanji the deck has taught by then.
    readable: bool = False
    options: _Switches = Field(default_factory=dict)
    count: SetSize = 10
    #: Every word in every exercise, instead of the one it is known least in.
    every: bool = False


class PracticeChoice(BaseModel):
    """The setup last used, and what the class covered then: once that changes, the class's decks apply again."""

    setup: PracticeSetup | None = None
    class_covers: list[Annotated[str, Field(max_length=128)]] | None = Field(default=None, max_length=3000)


class SavedSetup(BaseModel):
    id: str = Field(max_length=64)
    name: str = Field(min_length=1, max_length=64)
    setup: PracticeSetup


class SetupsChoice(BaseModel):
    setups: list[SavedSetup] = Field(max_length=30)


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
    size: SetSize


class BundleChoice(BaseModel):
    """The exercise a set is asked in; without one, the cards by turns."""

    mode: str | None = Field(default=None, max_length=32)
    options: _Switches = Field(default_factory=dict)
    #: How many it asks; without one, as many as the set usually has.
    size: SetSize | None = None


class BundlesChoice(BaseModel):
    review: BundleChoice | None = None
    tricky: BundleChoice | None = None
    favourites: BundleChoice | None = None
    new: BundleChoice | None = None
    draw: BundleChoice | None = None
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


class ActiveDecksChoice(BaseModel):
    """The decks new words come from."""

    decks: list[DeckPart] = Field(max_length=200)


class ScriptChoice(BaseModel):
    """How Japanese is written on screen: always in kanji, in the kanji the learner knows, or in kana;
    and whether furigana waits for a tap anywhere on the card (``tap``) or is always shown."""

    script: Literal["kanji", "learnt", "kana"]
    furigana: Literal["tap", "always"] = "tap"


class ClassDecksChoice(BaseModel):
    deck_ids: list[DeckId] = Field(max_length=50)


_GLOBAL: dict[str, type[BaseModel]] = {
    "focus": FocusChoice, "today": TodayChoice, "bundles": BundlesChoice, "words": WordsChoice,
    "order": OrderChoice, "activeDecks": ActiveDecksChoice, "setups": SetupsChoice, "script": ScriptChoice,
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
