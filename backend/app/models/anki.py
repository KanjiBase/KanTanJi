"""Bringing decks and progress over from Anki."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.models.kanjibase_copy import CopyUnit
from app.models.word import KanjiBaseWord

#: ``progress``: only what is known. ``deck``: that, and a deck of the learner's own.
#: ``kanjibase``: that, and a deck of only the words the order lacks: KanjiBase's deck has the others.
AnkiAction = Literal["progress", "deck", "skip", "kanjibase"]
_Name = Annotated[str, Field(max_length=512)]
_Language = Annotated[str, Field(pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")]


class AnkiDeckChoice(BaseModel):
    action: AnkiAction
    title: str | None = Field(default=None, max_length=64)
    #: The language the meanings on its cards are in, if not ``AnkiChoices.language``.
    language: _Language | None = None


class AnkiFields(BaseModel):
    """Which field of a note type is what."""

    word: _Name | None = None
    reading: _Name | None = None
    meaning: _Name | None = None


class AnkiChoices(BaseModel):
    """What the learner decided about an export; what is not said is as the preview suggests."""

    #: By the deck's name in Anki.
    decks: dict[_Name, AnkiDeckChoice] = Field(default_factory=dict, max_length=2000)
    #: By the note's id in Anki: the KanjiBase word it is, or ``None`` for one of the learner's own.
    words: dict[_Name, Annotated[str, Field(max_length=36)] | None] = Field(default_factory=dict, max_length=5000)
    #: By the note type's id.
    fields: dict[_Name, AnkiFields] = Field(default_factory=dict, max_length=500)
    #: The language the meanings on the learner's own cards are in.
    language: _Language = "en"


class AnkiCounts(BaseModel):
    """The notes of a deck, by what became of them."""

    #: A word or kanji KanjiBase has, or a word already in a deck of the learner's.
    recognised: int = 0
    #: Several words it could be: the learner is asked.
    unsure: int = 0
    #: Not in KanjiBase, with all a deck needs.
    own: int = 0
    #: Without a reading or a meaning.
    incomplete: int = 0
    #: Whole sentences.
    phrases: int = 0
    blank: int = 0
    #: Nothing Japanese found.
    other: int = 0


class AnkiDeckFound(BaseModel):
    name: str
    notes: int
    #: Reviews of what is recognised, and of everything.
    reviews: int
    all_reviews: int
    counts: AnkiCounts
    suggested: AnkiAction
    #: When an order has nearly all of its words: the decks of the order that do.
    kanjibase: list[CopyUnit] = []
    #: How many of its words that order lacks.
    extra: int = 0
    #: Its note types, by id.
    note_types: list[str]


class AnkiUnsure(BaseModel):
    note: str
    deck: str
    surface: str
    reading: str
    meaning: str
    candidates: list[KanjiBaseWord]


class AnkiNoteTypeFound(BaseModel):
    id: str
    name: str
    #: Every field, with what one of its notes has in it.
    fields: dict[str, str]
    chosen: AnkiFields


class AnkiPreview(BaseModel):
    decks: list[AnkiDeckFound]
    #: The first ones; ``unsure`` of the decks counts them all.
    unsure: list[AnkiUnsure]
    note_types: list[AnkiNoteTypeFound]
    #: Whether any card was ever reviewed: an export can be made without that.
    has_reviews: bool


class AnkiResult(BaseModel):
    #: Titles of the decks made.
    decks: list[str]
    #: Reviews that were not here yet, and the words and kanji the file knows about.
    reviews: int
    items: int
