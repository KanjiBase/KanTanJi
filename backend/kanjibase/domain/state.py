"""In-memory view of the whole content set.

The data is small (a few thousand kanji, tens of thousands of words), so checks
and generators load everything once and work on plain dicts. A proposal is
checked by overlaying its changes on the head state — the "virtual state" the
merge would produce.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from kanjibase.domain.documents import EntityType, word_home


@dataclass(frozen=True)
class Item:
    id: str
    type: EntityType
    data: dict[str, Any]


@dataclass(frozen=True)
class Overlay:
    """One pending change: ``data=None`` deletes."""

    id: str
    type: EntityType
    data: dict[str, Any] | None


class ContentState:
    """``language``: the language of every text but ``meaning`` (which carries
    all languages), when the state was composed for one; ``None`` when unknown."""

    def __init__(self, items: Iterable[Item] = (), *, language: str | None = None) -> None:
        self.language = language
        self._items: dict[str, Item] = {}
        for item in items:
            self._items[item.id] = item
        self._index()

    def _index(self) -> None:
        self.kanji_by_char: dict[str, Item] = {}
        #: Words listed under each kanji, anchored words included.
        self.vocab_by_kanji: dict[str, list[Item]] = defaultdict(list)
        #: Words written without kanji, anchored or not.
        self.kana_words: list[Item] = []
        self._by_type: dict[EntityType, list[Item]] = defaultdict(list)
        for item in self._items.values():
            self._by_type[item.type].append(item)
            if item.type is EntityType.kanji:
                # First one wins; duplicates are what the checks report.
                self.kanji_by_char.setdefault(item.data["char"], item)
            elif item.type is EntityType.vocab:
                home = word_home(item.data)
                if home:
                    self.vocab_by_kanji[home].append(item)
                if not item.data.get("kanji"):
                    self.kana_words.append(item)
        for words in (*self.vocab_by_kanji.values(), self.kana_words):
            words.sort(key=lambda w: (w.data.get("position", 0), w.data["tango"]))

    # -- access ----------------------------------------------------------
    def __contains__(self, entity_id: str) -> bool:
        return entity_id in self._items

    def __len__(self) -> int:
        return len(self._items)

    def get(self, entity_id: str) -> Item | None:
        return self._items.get(entity_id)

    def of_type(self, entity_type: EntityType) -> list[Item]:
        return self._by_type.get(entity_type, [])

    @property
    def kanji(self) -> list[Item]:
        return self.of_type(EntityType.kanji)

    @property
    def vocab(self) -> list[Item]:
        return self.of_type(EntityType.vocab)

    @property
    def collections(self) -> list[Item]:
        return self.of_type(EntityType.collection)

    @property
    def assets(self) -> list[Item]:
        return self.of_type(EntityType.asset)

    def __iter__(self) -> Iterator[Item]:
        return iter(self._items.values())

    # -- overlay ---------------------------------------------------------
    def with_changes(self, changes: Iterable[Overlay]) -> ContentState:
        items = dict(self._items)
        for change in changes:
            if change.data is None:
                items.pop(change.id, None)
            else:
                items[change.id] = Item(change.id, change.type, change.data)
        return ContentState(items.values(), language=self.language)
