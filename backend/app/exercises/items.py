"""What an answer is about, named the same in every deck.

``word:<id>``, ``kanji:学``: a KanjiBase word in two courses is one thing to
learn, so statistics and scheduling need a name for it that is not a deck's
row. A word from KanjiBase goes by its entity id, any other by its row's.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, get_args

from app.models.deck import KanjiEntry, RubySegment, VocabItem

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


class Item(Protocol):
    """What an exercise can ask about, a word or a kanji: what it takes to
    grade an answer about it and to record it."""

    @property
    def id(self) -> str: ...
    @property
    def surface(self) -> str: ...
    @property
    def reading(self) -> str: ...
    @property
    def segments(self) -> list[RubySegment]: ...
    @property
    def kb_entity_id(self) -> str | None: ...

    def meaning_in(self, language: str | None) -> str: ...


@dataclass(frozen=True)
class KanjiItem:
    """A kanji itself, as the deck teaches it. It has no one reading: which of
    its readings applies depends on the word."""

    entry: KanjiEntry
    reading: str = ""
    kb_entity_id: None = None

    @property
    def surface(self) -> str:
        return self.entry.kanji

    id = surface

    @property
    def segments(self) -> list[RubySegment]:
        return [RubySegment(text=self.surface)]

    def meaning_in(self, language: str | None) -> str:
        """In that language or not at all; ``None``: in the first it has."""
        meanings = self.entry.meanings
        return meanings.get(language, "") if language else next(iter(meanings.values()), "")


def ref_of(item: Item) -> ItemRef:
    if isinstance(item, KanjiItem):
        return ItemRef("kanji", item.surface)
    return ItemRef("word", item.kb_entity_id or item.id)


def names(ref: ItemRef, item: Item) -> bool:
    """Whether ``ref`` means this item. A word by its row too: a device whose copy
    of the deck predates the word's KanjiBase id knows no other name for it."""
    return ref == ref_of(item) or (not isinstance(item, KanjiItem) and ref == ItemRef("word", item.id))
