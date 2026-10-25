"""Deck, kanji and vocabulary persistence.

Public deck ids are the slug for built-in decks and the UUID for custom ones,
so URLs stay readable and survive a re-seed. Everything below this layer works
in UUIDs; :meth:`DeckRepository.resolve` is the only translation point.
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import models
from app.db.models import DeckKind
from app.models.deck import Deck, DeckMeta, KanjiEntry, Lesson, RubySegment, VocabItem
from app.services.deck_io import ParsedDeck

logger = logging.getLogger(__name__)


def _as_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return None


def public_id(deck: models.Deck) -> str:
    return deck.slug or str(deck.id)


class DeckRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- lookup ----------------------------------------------------------
    async def resolve(self, identifier: str) -> models.Deck | None:
        """Find a deck by its public id (slug or UUID)."""
        as_uuid = _as_uuid(identifier)
        stmt = select(models.Deck).where(
            models.Deck.id == as_uuid if as_uuid else models.Deck.slug == identifier
        )
        return await self._session.scalar(stmt)

    async def get_by_slug(self, slug: str) -> models.Deck | None:
        return await self._session.scalar(select(models.Deck).where(models.Deck.slug == slug))

    async def visible_decks(self, owner_id: uuid.UUID | None) -> list[models.Deck]:
        """The shared library, the user's own decks, and their classes' decks."""
        # An archived course stays resolvable (custom decks and homework point
        # into it) but is no longer offered.
        condition = (models.Deck.kind == DeckKind.library) & models.Deck.archived_at.is_(None)
        if owner_id is not None:
            # Classes you are enrolled in, plus classes you teach.
            enrolled = select(models.ClassroomMember.classroom_id).where(
                models.ClassroomMember.student_id == owner_id
            )
            taught = select(models.Classroom.id).where(models.Classroom.teacher_id == owner_id)
            condition = or_(
                condition,
                models.Deck.owner_id == owner_id,
                models.Deck.classroom_id.in_(enrolled),
                models.Deck.classroom_id.in_(taught),
            )
        stmt = select(models.Deck).where(condition).order_by(models.Deck.created_at)
        return list(await self._session.scalars(stmt))

    async def is_shared_with(self, deck: models.Deck, user_id: uuid.UUID) -> bool:
        """True when a class the user belongs to (or teaches) has this deck."""
        if deck.classroom_id is None:
            return False
        stmt = select(models.Classroom.id).where(
            models.Classroom.id == deck.classroom_id,
            or_(
                models.Classroom.teacher_id == user_id,
                models.Classroom.id.in_(
                    select(models.ClassroomMember.classroom_id).where(
                        models.ClassroomMember.student_id == user_id
                    )
                ),
            ),
        )
        return await self._session.scalar(stmt) is not None

    # -- materialising ---------------------------------------------------
    async def load(self, deck: models.Deck) -> Deck:
        """Turn a deck row into the full domain object, vocabulary included."""
        owns_content = deck.kind in models.CONTENT_KINDS
        source_id = deck.id if owns_content else deck.source_deck_id
        stmt = (
            select(models.DeckKanji)
            .where(models.DeckKanji.deck_id == source_id)
            .options(selectinload(models.DeckKanji.vocab), selectinload(models.DeckKanji.kanji))
            .order_by(models.DeckKanji.position)
        )
        rows = list(await self._session.scalars(stmt))

        keep_kanji: set[int] | None = None
        keep_vocab: set[uuid.UUID] | None = None
        if deck.kind is DeckKind.custom:
            keep_kanji = set(
                await self._session.scalars(
                    select(models.deck_selected_kanji.c.kanji_id).where(
                        models.deck_selected_kanji.c.deck_id == deck.id
                    )
                )
            )
            keep_vocab = set(
                await self._session.scalars(
                    select(models.deck_selected_vocab.c.vocab_item_id).where(
                        models.deck_selected_vocab.c.deck_id == deck.id
                    )
                )
            )

        source_public = public_id(deck) if owns_content else None
        if source_public is None and deck.source_deck_id is not None:
            source = await self._session.get(models.Deck, deck.source_deck_id)
            source_public = public_id(source) if source else str(deck.source_deck_id)

        entries: list[KanjiEntry] = []
        for row in rows:
            include_all = keep_kanji is None or row.kanji_id in keep_kanji
            items = [
                item
                for item in row.vocab
                if include_all or (keep_vocab is not None and item.id in keep_vocab)
            ]
            if not items:
                continue
            entries.append(
                KanjiEntry(
                    kanji=row.kanji.character,
                    kunyomi=list(row.kanji.kunyomi or []),
                    onyomi=list(row.kanji.onyomi or []),
                    meanings=dict(row.kanji.meanings or {}),
                    lesson=row.lesson.key if row.lesson is not None else None,
                    vocab=[
                        self._to_domain_vocab(item, row.kanji.character, source_public or "")
                        for item in items
                    ],
                )
            )

        # Lessons belong to the course. A custom deck built from a course keeps
        # its words' lesson keys (so it can still be filtered) but is itself
        # one list, so it reports no lessons of its own.
        lessons: list[Lesson] = []
        if owns_content:
            by_lesson: dict[str, list[str]] = defaultdict(list)
            for row in rows:
                if row.lesson is not None:
                    by_lesson[row.lesson.key].append(row.kanji.character)
            lesson_rows = await self._session.scalars(
                select(models.DeckLesson)
                .where(models.DeckLesson.deck_id == deck.id)
                .order_by(models.DeckLesson.position)
            )
            lessons = [
                Lesson(key=row.key, name=row.name, kanji=by_lesson.get(row.key, []))
                for row in lesson_rows
            ]

        return Deck(
            id=public_id(deck),
            db_id=deck.id,
            title=deck.title,
            entries=entries,
            lessons=lessons,
            release=deck.kb_release,
            is_custom=deck.kind is not DeckKind.library,
            kind=deck.kind.value,
            # `load` has no caller identity, so ownership is filled in by the
            # catalog, which does. Defaults to False: never claim it is yours.
            source_deck_id=None if owns_content else source_public,
        )

    @staticmethod
    def _to_domain_vocab(item: models.VocabItem, kanji: str, deck_id: str) -> VocabItem:
        return VocabItem(
            id=str(item.id),
            deck_id=deck_id,
            kanji=kanji,
            tango_raw=item.tango_raw,
            surface=item.surface,
            reading=item.reading,
            segments=[RubySegment.model_validate(segment) for segment in item.segments or []],
            imi=item.imi,
            meanings=dict(item.meanings or {}),
            labels=list(item.labels or []),
            level=item.level or 0,
        )

    # -- listing ---------------------------------------------------------
    async def metas(self, owner_id: uuid.UUID | None) -> list[DeckMeta]:
        """Deck summaries with counts, without loading any vocabulary."""
        decks = await self.visible_decks(owner_id)
        if not decks:
            return []

        content_ids = [d.id for d in decks if d.kind in models.CONTENT_KINDS]
        counts: dict[uuid.UUID, tuple[int, int]] = {}

        if content_ids:
            stmt = (
                select(
                    models.DeckKanji.deck_id,
                    func.count(func.distinct(models.DeckKanji.kanji_id)),
                    func.count(models.VocabItem.id),
                )
                .join(models.VocabItem, models.VocabItem.deck_kanji_id == models.DeckKanji.id)
                .where(models.DeckKanji.deck_id.in_(content_ids))
                .group_by(models.DeckKanji.deck_id)
            )
            for deck_id, kanji_count, vocab_count in await self._session.execute(stmt):
                counts[deck_id] = (kanji_count, vocab_count)

        custom = [d for d in decks if d.kind is DeckKind.custom]
        if custom:
            counts.update(await self._custom_counts([d.id for d in custom]))

        source_slugs = await self._public_ids({d.source_deck_id for d in custom if d.source_deck_id})

        lesson_counts: dict[uuid.UUID, int] = {}
        library_ids = [d.id for d in decks if d.kb_collection_id]
        if library_ids:
            stmt = (
                select(models.DeckLesson.deck_id, func.count(models.DeckLesson.id))
                .where(models.DeckLesson.deck_id.in_(library_ids))
                .group_by(models.DeckLesson.deck_id)
            )
            lesson_counts = dict((row[0], row[1]) for row in await self._session.execute(stmt))

        metas: list[DeckMeta] = []
        for deck in decks:
            kanji_count, vocab_count = counts.get(deck.id, (0, 0))
            metas.append(
                DeckMeta(
                    id=public_id(deck),
                    db_id=deck.id,
                    title=deck.title,
                    kanji_count=kanji_count,
                    vocab_count=vocab_count,
                    is_custom=deck.kind is not DeckKind.library,
                    kind=deck.kind.value,
                    is_owner=owner_id is not None and deck.owner_id == owner_id,
                    source_deck_id=source_slugs.get(deck.source_deck_id),
                    lesson_count=lesson_counts.get(deck.id, 0),
                    release=deck.kb_release,
                )
            )
        return metas

    async def _custom_counts(self, deck_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
        """Kanji and word counts for custom decks, in one query."""
        selected_kanji = (
            select(models.deck_selected_kanji.c.kanji_id)
            .where(models.deck_selected_kanji.c.deck_id == models.Deck.id)
            .scalar_subquery()
        )
        selected_vocab = (
            select(models.deck_selected_vocab.c.vocab_item_id)
            .where(models.deck_selected_vocab.c.deck_id == models.Deck.id)
            .scalar_subquery()
        )
        stmt = (
            select(
                models.Deck.id,
                func.count(func.distinct(models.DeckKanji.kanji_id)),
                func.count(func.distinct(models.VocabItem.id)),
            )
            .join(models.DeckKanji, models.DeckKanji.deck_id == models.Deck.source_deck_id)
            .join(models.VocabItem, models.VocabItem.deck_kanji_id == models.DeckKanji.id)
            .where(
                models.Deck.id.in_(deck_ids),
                or_(
                    models.DeckKanji.kanji_id.in_(selected_kanji),
                    models.VocabItem.id.in_(selected_vocab),
                ),
            )
            .group_by(models.Deck.id)
        )
        return {
            deck_id: (kanji_count, vocab_count)
            for deck_id, kanji_count, vocab_count in await self._session.execute(stmt)
        }

    async def _public_ids(self, deck_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not deck_ids:
            return {}
        stmt = select(models.Deck.id, models.Deck.slug).where(models.Deck.id.in_(deck_ids))
        return {row_id: slug or str(row_id) for row_id, slug in await self._session.execute(stmt)}

    # -- writing ---------------------------------------------------------
    async def upsert_kanji(self, characters: dict[str, tuple[list[str], list[str]]]) -> dict[str, int]:
        """Insert missing kanji, refresh readings, and return character -> id."""
        existing = {
            row.character: row
            for row in await self._session.scalars(
                select(models.Kanji).where(models.Kanji.character.in_(characters))
            )
        }
        for character, (kunyomi, onyomi) in characters.items():
            row = existing.get(character)
            if row is None:
                row = models.Kanji(character=character, kunyomi=kunyomi, onyomi=onyomi)
                self._session.add(row)
                existing[character] = row
            else:
                row.kunyomi = kunyomi
                row.onyomi = onyomi
        await self._session.flush()
        return {character: row.id for character, row in existing.items()}

    async def write_deck_content(self, parsed: ParsedDeck, *, owner_id: uuid.UUID) -> models.Deck:
        """Create a user's personal deck from a parsed document.

        A new deck every time, so imports never collide between accounts or
        overwrite one another. Library decks are not written here: they are
        synced from KanjiBase by ``LibraryRepository``, in place.
        """
        deck = models.Deck(
            slug=None,
            title=parsed.title,
            kind=DeckKind.personal,
            owner_id=owner_id,
        )
        self._session.add(deck)
        await self._session.flush()

        kanji_ids = await self.upsert_kanji(
            {entry.character: (entry.kunyomi, entry.onyomi) for entry in parsed.entries}
        )

        for position, entry in enumerate(parsed.entries):
            deck_kanji = models.DeckKanji(
                deck_id=deck.id, kanji_id=kanji_ids[entry.character], position=position
            )
            self._session.add(deck_kanji)
            await self._session.flush()
            for vocab_position, item in enumerate(entry.vocab):
                self._session.add(
                    models.VocabItem(
                        deck_kanji_id=deck_kanji.id,
                        position=vocab_position,
                        tango_raw=item.tango_raw,
                        surface=item.surface,
                        reading=item.reading,
                        imi=item.imi,
                        segments=item.segments,
                    )
                )
        await self._session.flush()
        return deck

    async def create_custom(
        self, *, owner_id: uuid.UUID, title: str, source: models.Deck
    ) -> models.Deck:
        deck = models.Deck(
            title=title,
            kind=DeckKind.custom,
            owner_id=owner_id,
            source_deck_id=source.id,
        )
        self._session.add(deck)
        await self._session.flush()
        return deck

    async def set_selection(
        self, deck: models.Deck, *, kanji_ids: list[int], vocab_ids: list[uuid.UUID]
    ) -> None:
        await self._session.execute(
            delete(models.deck_selected_kanji).where(
                models.deck_selected_kanji.c.deck_id == deck.id
            )
        )
        await self._session.execute(
            delete(models.deck_selected_vocab).where(
                models.deck_selected_vocab.c.deck_id == deck.id
            )
        )
        if kanji_ids:
            await self._session.execute(
                models.deck_selected_kanji.insert(),
                [{"deck_id": deck.id, "kanji_id": value} for value in kanji_ids],
            )
        if vocab_ids:
            await self._session.execute(
                models.deck_selected_vocab.insert(),
                [{"deck_id": deck.id, "vocab_item_id": value} for value in vocab_ids],
            )
        await self._session.flush()

    async def get_selection(self, deck: models.Deck) -> tuple[list[str], list[str]]:
        """Stored selections as public identifiers: kanji characters and vocab UUIDs."""
        kanji = list(
            await self._session.scalars(
                select(models.Kanji.character)
                .join(
                    models.deck_selected_kanji,
                    models.deck_selected_kanji.c.kanji_id == models.Kanji.id,
                )
                .where(models.deck_selected_kanji.c.deck_id == deck.id)
            )
        )
        vocab = list(
            await self._session.scalars(
                select(models.deck_selected_vocab.c.vocab_item_id).where(
                    models.deck_selected_vocab.c.deck_id == deck.id
                )
            )
        )
        return kanji, [str(value) for value in vocab]

    async def delete(self, deck: models.Deck) -> None:
        await self._session.delete(deck)
        await self._session.flush()

    async def count_owned(self, owner_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(models.Deck)
            .where(models.Deck.owner_id == owner_id)
        )
        return int(await self._session.scalar(stmt) or 0)

    # -- selection validation -------------------------------------------
    async def kanji_ids_in_deck(self, deck: models.Deck, characters: list[str]) -> dict[str, int]:
        """Map characters to ids, restricted to the ones this deck actually teaches."""
        stmt = (
            select(models.Kanji.character, models.Kanji.id)
            .join(models.DeckKanji, models.DeckKanji.kanji_id == models.Kanji.id)
            .where(models.DeckKanji.deck_id == deck.id, models.Kanji.character.in_(characters))
        )
        return {character: kanji_id for character, kanji_id in await self._session.execute(stmt)}

    async def vocab_ids_in_deck(self, deck: models.Deck, ids: list[str]) -> set[uuid.UUID]:
        parsed = [value for value in (_as_uuid(item) for item in ids) if value is not None]
        if not parsed:
            return set()
        stmt = (
            select(models.VocabItem.id)
            .join(models.DeckKanji, models.DeckKanji.id == models.VocabItem.deck_kanji_id)
            .where(models.DeckKanji.deck_id == deck.id, models.VocabItem.id.in_(parsed))
        )
        return set(await self._session.scalars(stmt))

    # -- text analyser ---------------------------------------------------
    async def library_vocab(self) -> list[VocabItem]:
        """Every word in the shared library.

        Feeds the text analyser's dictionary. Custom decks are skipped: they own
        no words of their own, only references.
        """
        stmt = (
            select(models.VocabItem, models.Kanji.character, models.Deck.slug, models.Deck.id)
            .join(models.DeckKanji, models.DeckKanji.id == models.VocabItem.deck_kanji_id)
            .join(models.Kanji, models.Kanji.id == models.DeckKanji.kanji_id)
            .join(models.Deck, models.Deck.id == models.DeckKanji.deck_id)
            .where(models.Deck.kind == DeckKind.library)
            .order_by(models.DeckKanji.position, models.VocabItem.position)
        )
        return [
            self._to_domain_vocab(item, character, slug or str(deck_id))
            for item, character, slug, deck_id in await self._session.execute(stmt)
        ]

    async def kanji_readings(self) -> dict[str, tuple[list[str], list[str]]]:
        """Every kanji in the library with its (kunyomi, onyomi) readings."""
        stmt = select(models.Kanji.character, models.Kanji.kunyomi, models.Kanji.onyomi)
        return {
            character: (list(kunyomi or []), list(onyomi or []))
            for character, kunyomi, onyomi in await self._session.execute(stmt)
        }
