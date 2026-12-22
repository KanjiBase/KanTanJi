"""What an answer is about, named the same in every deck.

``word:<id>``, ``kanji:学``: a KanjiBase word in two courses is one thing to
learn, so statistics and scheduling need a name for it that is not a deck's
row. A word from KanjiBase goes by its entity id, any other by its row's.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, get_args

from app.models.deck import VocabItem

ItemType = Literal["word", "kanji"]


@dataclass(frozen=True)
class ItemRef:
    type: ItemType
    id: str

    def __str__(self) -> str:
        return f"{self.type}:{self.id}"

    @classmethod
    def parse(cls, value: str) -> "ItemRef":
        """The reference written as ``value``; ``ValueError`` when it is none."""
        kind, separator, id_ = value.partition(":")
        if not separator or not id_ or kind not in get_args(ItemType):
            raise ValueError(f"Not an item: {value!r}")
        return cls(kind, id_)  # type: ignore[arg-type]


def ref_of(word: VocabItem) -> ItemRef:
    return ItemRef("word", word.kb_entity_id or word.id)


def names(ref: ItemRef, word: VocabItem) -> bool:
    """Whether ``ref`` means this word. By its row too: a device whose copy of
    the deck predates the word's KanjiBase id knows no other name for it."""
    return ref in (ref_of(word), ItemRef("word", word.id))
