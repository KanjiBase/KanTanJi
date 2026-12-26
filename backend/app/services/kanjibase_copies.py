"""Own decks that KanjiBase has too, and giving them up for KanjiBase's.

A deck brought over from Anki is often a copy of decks of an order. What was
learned belongs to KanjiBase's words already; what the copy has besides is
the learner's to place. Nothing is dropped unless they say so.
"""

from __future__ import annotations

import uuid
from collections import Counter
from dataclasses import dataclass, field

from app.db import models
from app.models.kanjibase_copy import CopyDecision, CopyDifference, CopyExtra, CopyFound, CopyText, CopyUnit
from app.repositories.deck_words_repository import DeckWordsRepository, LibraryWord, Placed
from app.services import kanjibase_words
from app.services.deck_catalog import DeckCatalog, DeckCatalogError
from app.services.deck_words import DeckWords
from app.services.item_names import ItemNames
from app.services.kana import to_hiragana
from app.core.config import Settings

#: A deck KanjiBase has this much of is a copy.
FITS = 0.9


@dataclass
class OrderWords:
    """The words of the orders KanjiBase publishes, to find others among."""

    words: list[LibraryWord]
    _by_entity: dict[str, list[LibraryWord]] = field(init=False)
    _by_text: dict[tuple[str, str], list[LibraryWord]] = field(init=False)

    def __post_init__(self) -> None:
        self._by_entity, self._by_text = {}, {}
        for word in self.words:
            if word.kb_entity_id:
                self._by_entity.setdefault(word.kb_entity_id, []).append(word)
            self._by_text.setdefault((word.surface, to_hiragana(word.reading)), []).append(word)

    def find(self, entity_id: str | None, surface: str, reading: str) -> list[LibraryWord]:
        """The same word in every order that has it. By its text only when that is one word."""
        if entity_id is not None:
            return self._by_entity.get(entity_id, [])
        found = self._by_text.get((surface, to_hiragana(reading)), [])
        return found if len({word.kb_entity_id for word in found}) == 1 else []

    def best(self, found: list[list[LibraryWord]]) -> uuid.UUID | None:
        """The order most of these words are in."""
        counts = Counter(deck_id for words in found for deck_id in {word.deck_id for word in words})
        return max(counts, key=lambda deck_id: (counts[deck_id], str(deck_id)), default=None)

    def units(self, found: list[LibraryWord]) -> list[CopyUnit]:
        """The decks of the one order these words are in, the ones that make up a good part of either marked."""
        if not found:
            return []
        of = Counter(word.lesson for word in self.words if word.deck_id == found[0].deck_id)
        mine = Counter(word.lesson for word in found)
        return [
            CopyUnit(
                deck_id=found[0].public_deck_id, lesson=lesson, words=mine[lesson], of=of[lesson],
                suggested=2 * mine[lesson] >= min(of[lesson], len(found)),
            )
            for lesson in of
            if mine[lesson]
        ]


@dataclass
class _Compared:
    deck: models.Deck
    order: uuid.UUID | None
    words: list[Placed]
    #: Each word the order has, with the order's own.
    same: list[tuple[models.VocabItem, LibraryWord]]
    extras: list[models.VocabItem]


class KanjiBaseCopies:
    def __init__(
        self, rows: DeckWordsRepository, catalog: DeckCatalog, words: DeckWords, names: ItemNames, settings: Settings
    ) -> None:
        self._rows = rows
        self._catalog = catalog
        self._words = words
        self._names = names
        self._settings = settings

    async def compare(self, user_id: str, deck_id: uuid.UUID) -> CopyFound:
        compared, orders = await self._compare(user_id, deck_id)
        if compared.order is None:
            return CopyFound(total=len(compared.words), extras=[_extra(word) for word in compared.extras])
        return CopyFound(
            order=compared.same[0][1].public_deck_id,
            total=len(compared.words),
            matched=len(compared.same),
            fits=len(compared.same) >= FITS * len(compared.words),
            units=orders.units([theirs for _, theirs in compared.same]),
            extras=[_extra(word) for word in compared.extras],
            differences=[
                *(one for mine, theirs in compared.same if (one := _word_difference(mine, theirs))),
                *(one for section in await self._rows.sections(compared.deck) if (one := _kanji_difference(section))),
            ],
        )

    async def replace(self, user_id: str, deck_id: uuid.UUID, decision: CopyDecision) -> list[str]:
        """Give the deck up for KanjiBase's. Returns the ids of the decks its other words went to."""
        compared, _ = await self._compare(user_id, deck_id)
        if compared.order is None:
            raise DeckCatalogError("KanjiBase has no deck with these words.")
        decided = [
            *(word for group in decision.move for word in group.word_ids),
            *(link.word_id for link in decision.link),
            *decision.drop,
        ]
        if sorted(decided) != sorted(word.id for word in compared.extras):
            raise DeckCatalogError("The deck has changed since. Look at it again and decide about its other words.")
        await self._link(compared, decision)

        went_to: list[str] = []
        for group in decision.move:
            moved = await self._words.carry(
                user_id, deck_id, group.word_ids, target_id=group.to_deck, new_title=group.new_title
            )
            went_to.append(str(moved.deck_id))
        # Decks built from it go on with KanjiBase's words.
        await self._rows.pick_one_by_one(list({section.id for _, section in compared.words}))
        for mine, theirs in compared.same:
            await self._rows.pick_instead(mine.id, theirs.id)
        await self._rows.add_source(compared.order, [theirs.id for _, theirs in compared.same])
        await self._names.joined(
            [(str(mine.id), theirs.kb_entity_id, theirs.kb_entity_id) for mine, theirs in compared.same if not mine.kb_entity_id]
        )
        await self._rows.move_statistics([deck_id], compared.order)
        await self._rows.flush()
        await self._catalog.delete_deck(str(deck_id), user_id)
        await self._rows.commit()
        return went_to

    async def _link(self, compared: _Compared, decision: CopyDecision) -> None:
        """What is known about these words goes to KanjiBase's, which they are."""
        if not decision.link:
            return
        extras = {word.id: word for word in compared.extras}
        async with kanjibase_words.client_for(self._settings) as client:
            there = await kanjibase_words.find_all(client, [link.kb_entity_id for link in decision.link])
        for link in decision.link:
            if link.kb_entity_id not in there:
                raise DeckCatalogError("KanjiBase no longer has one of the words chosen.")
            if extras[link.word_id].kb_entity_id is not None:
                raise DeckCatalogError("One of the words is linked to KanjiBase already.")
        await self._names.joined([(str(link.word_id), link.kb_entity_id, link.kb_entity_id) for link in decision.link])

    async def _compare(self, user_id: str, deck_id: uuid.UUID) -> tuple[_Compared, OrderWords]:
        decks = await self._rows.own_decks(uuid.UUID(user_id), [deck_id])
        if not decks:
            raise DeckCatalogError("Only your own imported decks can be replaced.")
        orders = OrderWords(await self._rows.library_words())
        words = await self._rows.words(decks[0])
        found = [orders.find(word.kb_entity_id, word.surface, word.reading) for word, _ in words]
        order = orders.best(found)
        same, extras = [], []
        for (word, _), candidates in zip(words, found, strict=True):
            theirs = next((one for one in candidates if one.deck_id == order), None)
            if theirs is None:
                extras.append(word)
            else:
                same.append((word, theirs))
        return _Compared(decks[0], order, words, same, extras), orders


def _extra(word: models.VocabItem) -> CopyExtra:
    return CopyExtra(
        id=word.id, surface=word.surface, reading=word.reading, meanings=word.meanings or {"": word.imi},
        linked=word.kb_entity_id is not None,
    )


def _same_text(mine: str, theirs: str) -> bool:
    return " ".join(mine.split()).casefold() == " ".join(theirs.split()).casefold()


def _meanings_differ(mine: dict[str, str], theirs: dict[str, str]) -> bool:
    """Whether something of the learner's would no longer be there. A meaning
    in no language in particular (``""``) may be in any of KanjiBase's."""
    return any(
        text.strip() and not any(_same_text(text, one) for one in ([theirs.get(language, "")] if language else theirs.values()))
        for language, text in mine.items()
    )


def _word_difference(mine: models.VocabItem, theirs: LibraryWord) -> CopyDifference | None:
    meanings = mine.meanings or {"": mine.imi}
    if (mine.surface, mine.reading) == (theirs.surface, theirs.reading) and not _meanings_differ(meanings, theirs.meanings):
        return None
    return CopyDifference(
        kind="word",
        mine=CopyText(title=mine.surface, reading=mine.reading, meanings=meanings),
        theirs=CopyText(title=theirs.surface, reading=theirs.reading, meanings=theirs.meanings),
    )


def _kanji_difference(section: models.DeckKanji) -> CopyDifference | None:
    """Only a kanji the deck says something of its own about can differ."""
    kanji = section.kanji
    if kanji is None:
        return None
    readings = [*(section.onyomi or []), *(section.kunyomi or [])]
    theirs = [*(kanji.onyomi or []), *(kanji.kunyomi or [])]
    meanings = section.meanings or {}
    if (not readings or set(readings) == set(theirs)) and not _meanings_differ(meanings, kanji.meanings or {}):
        return None
    return CopyDifference(
        kind="kanji",
        mine=CopyText(title=kanji.character, reading=", ".join(readings), meanings=meanings),
        theirs=CopyText(title=kanji.character, reading=", ".join(theirs), meanings=kanji.meanings or {}),
    )
