"""Which words of a deck an exercise draws from."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

_Lesson = Annotated[str, Field(max_length=64)]
_Tag = Annotated[str, Field(max_length=128)]
_Character = Annotated[str, Field(min_length=1, max_length=2)]
_WordId = Annotated[str, Field(max_length=64)]


class WordSelection(BaseModel):
    """Everything chosen has to hold; whatever is empty or left out limits nothing.

    Characters are named rather than numbered: their numbers shift when a
    course is updated. ``PoolOptions`` in ``frontend/src/offline/generators.ts``
    is the same choice on the device, and ``data/selection-fixtures.json``
    holds both to the same answers.
    """

    lesson_keys: list[_Lesson] | None = Field(default=None, max_length=200)
    #: Only words up to this importance level.
    max_level: int | None = Field(default=None, ge=0, le=9)
    #: Only words with one of these tags from each group they are in.
    labels: list[_Tag] | None = Field(default=None, max_length=100)
    #: Only the words listed under these kanji.
    characters: list[_Character] | None = Field(default=None, max_length=3000)
    #: Only words that can be read by whoever has learnt the deck up to this
    #: kanji. Once the deck no longer has it, up to the last kanji chosen.
    readable_to: _Character | None = None
    #: Only these words.
    word_ids: list[_WordId] | None = Field(default=None, max_length=1000)

    def same_as(self, other: WordSelection) -> bool:
        """Whether it chooses the same, in whatever order it is listed."""

        def key(one: WordSelection) -> tuple:
            return (
                *(frozenset(part or ()) for part in (one.lesson_keys, one.labels, one.characters, one.word_ids)),
                one.max_level,
                one.readable_to,
            )

        return key(self) == key(other)
