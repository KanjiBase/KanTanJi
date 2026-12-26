"""Words changing decks: the rows stay, so everything that names them does too."""

from __future__ import annotations

import uuid
from typing import NamedTuple

from sqlalchemy import delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import models
from app.db.models import DeckKind


class Placed(NamedTuple):
    word: models.VocabItem
    section: models.DeckKanji


class LibraryWord(NamedTuple):
    """A word of an order, with the deck of it that teaches it."""

    id: uuid.UUID
    deck_id: uuid.UUID
    #: The deck's id as devices know it.
    public_deck_id: str
    lesson: str | None
    kb_entity_id: str
    surface: str
    reading: str
    meanings: dict[str, str]


class DeckWordsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def flush(self) -> None:
        await self._session.flush()

    async def commit(self) -> None:
        await self._session.commit()

    async def own_decks(self, owner_id: uuid.UUID, deck_ids: list[uuid.UUID]) -> list[models.Deck]:
        """The imported decks of this user's among them, locked until the
        transaction ends, always in the same order so two requests cannot wait
        for each other."""
        rows = await self._session.scalars(
            select(models.Deck)
            .where(models.Deck.id.in_(deck_ids), models.Deck.owner_id == owner_id, models.Deck.kind == DeckKind.personal)
            .order_by(models.Deck.id)
            .with_for_update()
        )
        found = {row.id: row for row in rows}
        return [found[deck_id] for deck_id in deck_ids if deck_id in found]

    async def sections(self, deck: models.Deck) -> list[models.DeckKanji]:
        """In order, the words without kanji last."""
        rows = list(
            await self._session.scalars(
                select(models.DeckKanji)
                .where(models.DeckKanji.deck_id == deck.id)
                .options(selectinload(models.DeckKanji.kanji))
                .order_by(models.DeckKanji.position, models.DeckKanji.id)
            )
        )
        return sorted(rows, key=lambda row: row.kanji_id is None)

    async def words(self, deck: models.Deck) -> list[Placed]:
        """In the deck's order."""
        rows = await self._session.execute(
            select(models.VocabItem, models.DeckKanji)
            .join(models.DeckKanji, models.VocabItem.deck_kanji_id == models.DeckKanji.id)
            .where(models.DeckKanji.deck_id == deck.id)
            .order_by(
                models.DeckKanji.kanji_id.is_(None),
                models.DeckKanji.position,
                models.DeckKanji.id,
                models.VocabItem.position,
                models.VocabItem.id,
            )
        )
        return [Placed(*row) for row in rows]

    async def library_words(self) -> list[LibraryWord]:
        """Every word of the orders that are offered, in their order."""
        word, section, lesson = models.VocabItem, models.DeckKanji, models.DeckLesson
        rows = await self._session.execute(
            select(word.id, section.deck_id, models.Deck.slug, lesson.key, word.kb_entity_id, word.surface, word.reading, word.meanings)
            .join(section, word.deck_kanji_id == section.id)
            .join(models.Deck, models.Deck.id == section.deck_id)
            .outerjoin(lesson, lesson.id == func.coalesce(word.lesson_id, section.lesson_id))
            .where(
                models.Deck.kind == DeckKind.library, models.Deck.archived_at.is_(None), word.kb_entity_id.is_not(None)
            )
            .order_by(section.deck_id, lesson.position, section.position, word.position)
        )
        return [LibraryWord(word_id, deck_id, slug or str(deck_id), *rest) for word_id, deck_id, slug, *rest in rows]

    async def lessons(self, deck: models.Deck) -> list[models.DeckLesson]:
        return list(
            await self._session.scalars(
                select(models.DeckLesson)
                .where(models.DeckLesson.deck_id == deck.id)
                .order_by(models.DeckLesson.position, models.DeckLesson.id)
            )
        )

    async def add_lesson(self, deck: models.Deck, name: str, position: int) -> models.DeckLesson:
        row = models.DeckLesson(deck_id=deck.id, key=uuid.uuid4().hex[:12], name=name, position=position)
        self._session.add(row)
        await self._session.flush()
        return row

    async def delete_lessons(self, lessons: list[models.DeckLesson]) -> None:
        for lesson in lessons:
            await self._session.delete(lesson)
        await self._session.flush()

    async def add_section(
        self, deck: models.Deck, like: models.DeckKanji, *, position: int, lesson: models.DeckLesson | None
    ) -> models.DeckKanji:
        """A section for the same kanji, with what the other deck says about it."""
        row = models.DeckKanji(
            deck_id=deck.id, kanji_id=like.kanji_id, position=position,
            kunyomi=like.kunyomi, onyomi=like.onyomi, meanings=like.meanings,
            lesson_id=lesson.id if lesson else None,
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def copy(
        self, word: models.VocabItem, section: models.DeckKanji, *, position: int, lesson: models.DeckLesson | None
    ) -> models.VocabItem:
        row = models.VocabItem(
            id=uuid.uuid4(), deck_kanji_id=section.id, position=position, lesson_id=lesson.id if lesson else None,
            tango_raw=word.tango_raw, surface=word.surface, reading=word.reading, imi=word.imi,
            segments=list(word.segments), kb_entity_id=word.kb_entity_id, meanings=dict(word.meanings or {}),
            labels=list(word.labels or []), notes=dict(word.notes or {}), examples=list(word.examples or []),
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def delete_words(self, word_ids: list[uuid.UUID]) -> None:
        await self._session.execute(delete(models.VocabItem).where(models.VocabItem.id.in_(word_ids)))

    async def delete_empty_sections(self, deck: models.Deck) -> None:
        filled = select(models.VocabItem.deck_kanji_id)
        await self._session.execute(
            delete(models.DeckKanji).where(models.DeckKanji.deck_id == deck.id, models.DeckKanji.id.not_in(filled))
        )

    # -- decks built from these ------------------------------------------------
    async def pick_one_by_one(self, section_ids: list[int]) -> None:
        """Decks built with whole sections name each of their words instead, so
        a word stays in them wherever it goes."""
        whole, picked = models.deck_selected_entries, models.deck_selected_vocab
        await self._session.execute(
            insert(picked)
            .from_select(
                ["deck_id", "vocab_item_id"],
                select(whole.c.deck_id, models.VocabItem.id)
                .join(models.VocabItem, models.VocabItem.deck_kanji_id == whole.c.deck_kanji_id)
                .where(whole.c.deck_kanji_id.in_(section_ids)),
            )
            .on_conflict_do_nothing()
        )

    async def pick_instead(self, old: uuid.UUID, new: uuid.UUID) -> None:
        """Decks built with one word get the other, in the same lesson of theirs."""
        for table in (models.deck_selected_vocab, models.deck_lesson_vocab):
            others = [column for column in table.c if column.name != "vocab_item_id"]
            await self._session.execute(
                insert(table)
                .from_select(
                    [*(column.name for column in others), "vocab_item_id"],
                    select(*others, literal(new, models.VocabItem.id.type)).where(table.c.vocab_item_id == old),
                )
                .on_conflict_do_nothing()
            )

    async def add_source(self, source_id: uuid.UUID, word_ids: list[uuid.UUID]) -> None:
        """Every deck built with one of these words now also draws on this deck."""
        links, picked = models.deck_sources, models.deck_selected_vocab
        last = (
            select(func.coalesce(func.max(links.c.position), -1) + 1)
            .where(links.c.deck_id == picked.c.deck_id)
            .correlate(picked)
            .scalar_subquery()
        )
        await self._session.execute(
            insert(links)
            .from_select(
                ["deck_id", "source_deck_id", "position"],
                select(picked.c.deck_id, literal(source_id, models.Deck.id.type), last)
                .where(picked.c.vocab_item_id.in_(word_ids))
                .distinct(),
            )
            .on_conflict_do_nothing()
        )

    async def move_statistics(self, old: list[uuid.UUID], new: uuid.UUID) -> None:
        event = models.AnswerEvent
        await self._session.execute(update(event).where(event.deck_id.in_(old)).values(deck_id=new))
