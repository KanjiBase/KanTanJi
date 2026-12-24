"""One word on its way into a learner's own deck, and KanjiBase's word it may be."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.models.deck import RubySegment

#: Where the learner's word and KanjiBase's differ: take KanjiBase's, or keep
#: the learner's own text and only link the two.
KanjiBaseChoice = Literal["replace", "keep"]


class KanjiBaseWord(BaseModel):
    """A word as KanjiBase has it now, whether or not a course teaches it."""

    kb_entity_id: str
    tango: str
    surface: str
    reading: str
    segments: list[RubySegment]
    meanings: dict[str, str]
    #: Its grammar labels and tags, as one list, as a course's words have them.
    labels: list[str] = []
    #: One of its spellings or readings is exactly what was looked up.
    exact: bool = False


class DictionaryReading(BaseModel):
    """How a dictionary reads a written form; it knows no meanings."""

    reading: str
    #: With furigana markup, as a deck stores a word.
    tango: str


class WordLookup(BaseModel):
    #: Exact matches first.
    words: list[KanjiBaseWord]
    readings: list[DictionaryReading]
