"""Merging one's own decks, and moving words between them.

Words keep their rows, so what was learned about them, stars and decks built
with them stay as they are. A word both decks have is kept once: the row linked
to KanjiBase, else the one already there, takes over what is known about the
other.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from app.db import models
from app.repositories.deck_words_repository import DeckWordsRepository, Placed
from app.services.deck_catalog import DeckCatalog, DeckCatalogError
from app.services.deck_io import MAX_LABELS, MAX_LESSONS
from app.services.item_names import ItemNames
from app.services.kana import to_hiragana

#: What becomes of the lessons of merged decks: they stay, each deck is one, or there are none.
MergeParts = Literal["keep", "decks", "none"]

_Lesson = models.DeckLesson | None
_LessonOf = Callable[[Placed], _Lesson]


@dataclass
class Moved:
    moved: int = 0
    #: Words the other deck had already.
    joined: int = 0
    deck_id: uuid.UUID | None = None


@dataclass
class _Target:
    """The deck words go to, as far as it is filled."""

    deck: models.Deck
    sections: dict[int | None, models.DeckKanji]
    by_entity: dict[str, models.VocabItem] = field(default_factory=dict)
    by_text: dict[tuple[str, str], list[models.VocabItem]] = field(default_factory=dict)
    positions: dict[int, int] = field(default_factory=dict)

    def has(self, word: models.VocabItem) -> models.VocabItem | None:
        if word.kb_entity_id and word.kb_entity_id in self.by_entity:
            return self.by_entity[word.kb_entity_id]
        alike = self.by_text.get(_text(word), [])
        # Two of KanjiBase's words can be written the same and still be two words.
        return next((one for one in alike if not (one.kb_entity_id and word.kb_entity_id)), None)

    def put(self, word: models.VocabItem) -> None:
        if word.kb_entity_id:
            self.by_entity[word.kb_entity_id] = word
        self.by_text.setdefault(_text(word), []).append(word)

    def replace(self, old: models.VocabItem, new: models.VocabItem) -> None:
        self.by_text[_text(old)].remove(old)
        self.put(new)

    def next_position(self, section: models.DeckKanji) -> int:
        position = self.positions.get(section.id, 0)
        self.positions[section.id] = position + 1
        return position


class DeckWords:
    def __init__(self, repository: DeckWordsRepository, catalog: DeckCatalog, names: ItemNames) -> None:
        self._rows = repository
        self._catalog = catalog
        self._names = names

    async def merge(self, user_id: str, deck_ids: list[uuid.UUID], title: str, parts: MergeParts) -> uuid.UUID:
        """All of them into the first one, which gets the new name; the others go."""
        deck_ids = list(dict.fromkeys(deck_ids))
        if len(deck_ids) < 2:
            raise DeckCatalogError("Choose at least two decks to merge.")
        decks = await self._own(user_id, deck_ids)
        first, rest = decks[0], decks[1:]
        lesson_of = await self._merged_lessons(decks, parts)
        target = await self._target(first)
        for deck in rest:
            await self._bring(target, await self._rows.words(deck), lesson_of)
        await self._rows.move_statistics([deck.id for deck in rest], first.id)
        await self._catalog.rename(str(first.id), user_id, title)
        for deck in rest:
            await self._catalog.delete_deck(str(deck.id), user_id)
        await self._rows.commit()
        return deck_ids[0]

    async def move(
        self,
        user_id: str,
        source_id: uuid.UUID,
        word_ids: list[uuid.UUID],
        *,
        target_id: uuid.UUID | None,
        new_title: str = "",
        lesson_key: str | None = None,
        copy: bool = False,
    ) -> Moved:
        """Words of one deck into another, or without one into a new deck of this name."""
        result = await self.carry(
            user_id, source_id, word_ids, target_id=target_id, new_title=new_title, lesson_key=lesson_key, copy=copy
        )
        await self._rows.commit()
        return result

    async def carry(
        self,
        user_id: str,
        source_id: uuid.UUID,
        word_ids: list[uuid.UUID],
        *,
        target_id: uuid.UUID | None,
        new_title: str = "",
        lesson_key: str | None = None,
        copy: bool = False,
    ) -> Moved:
        """``move`` as a part of something larger, which commits."""
        if source_id == target_id:
            raise DeckCatalogError("The words are in that deck already.")
        if target_id is None:
            target_id = await self._catalog.create_personal(user_id, new_title)
        source, deck = await self._own(user_id, [source_id, target_id])
        wanted = set(word_ids)
        words = [placed for placed in await self._rows.words(source) if placed.word.id in wanted]
        if len(words) != len(wanted):
            raise DeckCatalogError("Some of those words are no longer in the deck. Open it again.")
        lesson = None
        if lesson_key is not None:
            lesson = next((one for one in await self._rows.lessons(deck) if one.key == lesson_key), None)
            if lesson is None:
                raise DeckCatalogError("The deck no longer has that lesson.")
        result = await self._bring(await self._target(deck), words, lambda _: lesson, copy=copy)
        if not copy:
            await self._rows.delete_empty_sections(source)
        result.deck_id = target_id
        return result

    async def _own(self, user_id: str, deck_ids: list[uuid.UUID]) -> list[models.Deck]:
        decks = await self._rows.own_decks(uuid.UUID(user_id), deck_ids)
        if len(decks) != len(deck_ids):
            raise DeckCatalogError("Only your own imported decks can be changed this way.")
        return decks

    async def _target(self, deck: models.Deck) -> _Target:
        target = _Target(deck, {section.kanji_id: section for section in await self._rows.sections(deck)})
        for word, section in await self._rows.words(deck):
            target.put(word)
            target.positions[section.id] = max(target.positions.get(section.id, 0), word.position + 1)
        return target

    async def _merged_lessons(self, decks: list[models.Deck], parts: MergeParts) -> _LessonOf:
        """Gives the first deck the lessons it needs; returns where a word of the others belongs."""
        first, rest = decks[0], decks[1:]
        own = await self._rows.lessons(first)
        if parts != "keep":
            made: dict[uuid.UUID, models.DeckLesson] = {}
            if parts == "decks":
                for position, deck in enumerate(decks):
                    made[deck.id] = await self._rows.add_lesson(first, deck.title, position)
            home = made[first.id].id if made else None
            for section in await self._rows.sections(first):
                section.lesson_id = home if section.kanji_id else None
            for word, section in await self._rows.words(first):
                word.lesson_id = None if section.kanji_id else home
            await self._rows.flush()
            await self._rows.delete_lessons(own)
            return lambda placed: made.get(placed.section.deck_id)
        theirs = [lesson for deck in rest for lesson in await self._rows.lessons(deck)]
        if len(own) + len(theirs) > MAX_LESSONS:
            raise DeckCatalogError(f"A deck can have at most {MAX_LESSONS} lessons.")
        kept = {
            lesson.id: await self._rows.add_lesson(first, lesson.name, len(own) + position)
            for position, lesson in enumerate(theirs)
        }
        return lambda placed: kept.get(placed.word.lesson_id or placed.section.lesson_id)

    async def _bring(self, target: _Target, words: list[Placed], lesson_of: _LessonOf, *, copy: bool = False) -> Moved:
        result = Moved()
        if not copy:
            await self._rows.pick_one_by_one(list({section.id for _, section in words}))
        gone: list[uuid.UUID] = []
        renamed: list[tuple[models.VocabItem, models.VocabItem]] = []
        for placed in words:
            word, old_section = placed
            lesson = lesson_of(placed)
            there = target.has(word)
            if there is not None and copy:
                result.joined += 1
                continue
            if there is not None and not (word.kb_entity_id and not there.kb_entity_id):
                _complete(there, word)
                await self._rows.pick_instead(word.id, there.id)
                renamed.append((word, there))
                gone.append(word.id)
                result.joined += 1
                continue
            section = target.sections.get(old_section.kanji_id)
            if section is None:
                position = max((one.position for one in target.sections.values()), default=-1) + 1
                section = await self._rows.add_section(
                    target.deck, old_section, position=position, lesson=lesson if old_section.kanji_id else None
                )
                target.sections[old_section.kanji_id] = section
            # Words with kanji follow their kanji's lesson; the others name their own.
            own_lesson = lesson if section.kanji_id is None else None
            position = target.next_position(section)
            if copy:
                word = await self._rows.copy(word, section, position=position, lesson=own_lesson)
            else:
                word.deck_kanji_id, word.position = section.id, position
                word.lesson_id = own_lesson.id if own_lesson else None
            if there is not None:
                # The one that is KanjiBase's stays, and takes the other's place.
                _complete(word, there)
                await self._rows.pick_instead(there.id, word.id)
                renamed.append((there, word))
                gone.append(there.id)
                target.replace(there, word)
                result.joined += 1
            else:
                target.put(word)
                result.moved += 1
        await self._rows.flush()
        if not copy:
            await self._names.joined([(str(old.id), str(new.id), new.kb_entity_id) for old, new in renamed if not old.kb_entity_id])
            await self._rows.add_source(target.deck.id, [word.id for word, _ in words] + [kept.id for _, kept in renamed])
            await self._rows.delete_words(gone)
        await self._rows.delete_empty_sections(target.deck)
        return result


def _text(word: models.VocabItem) -> tuple[str, str]:
    return word.surface, to_hiragana(word.reading)


def _complete(kept: models.VocabItem, gone: models.VocabItem) -> None:
    """What only the other one says is not lost: a language, a tag."""
    kept.meanings = {**(gone.meanings or {}), **(kept.meanings or {})}
    kept.labels = list(dict.fromkeys([*(kept.labels or []), *(gone.labels or [])]))[:MAX_LABELS]
