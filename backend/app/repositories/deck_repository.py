"""Deck, kanji and vocabulary persistence.

Public deck ids are the slug for built-in decks and the UUID for custom ones,
so URLs stay readable and survive a re-seed. Everything below this layer works
in UUIDs; :meth:`DeckRepository.resolve` is the only translation point.
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import String, cast, delete, func, or_, select, update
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
            links = models.deck_classrooms.c
            shared = select(links.deck_id).where(
                or_(links.classroom_id.in_(enrolled), links.classroom_id.in_(taught))
            )
            condition = or_(
                condition,
                models.Deck.owner_id == owner_id,
                models.Deck.id.in_(shared),
            )
        stmt = select(models.Deck).where(condition).order_by(models.Deck.created_at)
        return list(await self._session.scalars(stmt))

    async def is_shared_with(self, deck: models.Deck, user_id: uuid.UUID) -> bool:
        """True when a class the user belongs to (or teaches) has this deck."""
        links = models.deck_classrooms.c
        stmt = (
            select(models.Classroom.id)
            .join(models.deck_classrooms, links.classroom_id == models.Classroom.id)
            .where(
                links.deck_id == deck.id,
                or_(
                    models.Classroom.teacher_id == user_id,
                    models.Classroom.id.in_(
                        select(models.ClassroomMember.classroom_id).where(
                            models.ClassroomMember.student_id == user_id
                        )
                    ),
                ),
            )
            .limit(1)
        )
        return await self._session.scalar(stmt) is not None

    # -- materialising ---------------------------------------------------
    async def load(self, deck: models.Deck) -> Deck:
        """Turn a deck row into the full domain object, vocabulary included.

        A content deck (library or personal) lists its own rows. A custom deck
        is resolved from its sources, one level deep: the selected sections
        and words of each, merged by kanji. Its entries look exactly like a
        content deck's, so nothing downstream has to know the difference.
        """
        if deck.kind in models.CONTENT_KINDS:
            return await self._load_content(deck)
        return await self._load_custom(deck)

    async def _load_content(self, deck: models.Deck) -> Deck:
        rows = await self._section_rows(select(models.DeckKanji).where(models.DeckKanji.deck_id == deck.id))
        deck_public = public_id(deck)
        entries = [
            self._to_entry(row, row.vocab, deck_public)
            for row in sorted(rows, key=_entry_order)
            if row.vocab
        ]

        # Lessons belong to the course. A custom deck built from a course keeps
        # its words' lesson keys (so it can still be filtered) but is itself
        # one list, so it reports no lessons of its own.
        by_lesson: dict[str, list[str]] = defaultdict(list)
        for row in rows:
            if row.lesson is not None and row.kanji is not None:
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
            id=deck_public,
            db_id=deck.id,
            title=deck.title,
            entries=entries,
            lessons=lessons,
            release=deck.kb_release,
            is_custom=deck.kind is not DeckKind.library,
            kind=deck.kind.value,
        )

    async def _load_custom(self, deck: models.Deck) -> Deck:
        sources = await self.sources_of(deck)
        readable = [source for source in sources if await self._source_readable(deck, source)]
        order = {source.id: index for index, source in enumerate(readable)}
        publics = {source.id: public_id(source) for source in readable}

        selected_entries = select(models.deck_selected_entries.c.deck_kanji_id).where(
            models.deck_selected_entries.c.deck_id == deck.id
        )
        selected_vocab = set(
            await self._session.scalars(
                select(models.deck_selected_vocab.c.vocab_item_id).where(
                    models.deck_selected_vocab.c.deck_id == deck.id
                )
            )
        )
        whole = set(await self._session.scalars(selected_entries))
        rows: list[models.DeckKanji] = []
        if readable:
            rows = await self._section_rows(
                select(models.DeckKanji).where(
                    models.DeckKanji.deck_id.in_(list(order)),
                    or_(
                        models.DeckKanji.id.in_(whole),
                        models.DeckKanji.id.in_(
                            select(models.VocabItem.deck_kanji_id).where(
                                models.VocabItem.id.in_(selected_vocab)
                            )
                        ),
                    ),
                )
            )
        rows.sort(key=lambda row: (order[row.deck_id], *_entry_order(row)))

        # Merged by kanji, so the same kanji from two sources is one entry:
        # the first source gives its readings, meaning and lesson, later ones
        # add words. A KanjiBase word two courses share is listed once.
        merged: dict[str, KanjiEntry] = {}
        seen_words: set[str] = set()
        for row in rows:
            items = [
                item
                for item in row.vocab
                if row.id in whole or item.id in selected_vocab
            ]
            fresh = []
            for item in items:
                key = item.kb_entity_id or str(item.id)
                if key in seen_words:
                    continue
                seen_words.add(key)
                fresh.append(item)
            if not fresh:
                continue
            entry = self._to_entry(row, fresh, publics[row.deck_id])
            existing = merged.get(entry.kanji)
            if existing is None:
                merged[entry.kanji] = entry
            else:
                existing.vocab.extend(entry.vocab)
        entries = sorted(merged.values(), key=lambda entry: entry.kana)

        source_ids = [publics.get(source.id) or public_id(source) for source in sources]
        return Deck(
            id=public_id(deck),
            db_id=deck.id,
            title=deck.title,
            entries=entries,
            lessons=[],
            is_custom=True,
            kind=deck.kind.value,
            source_deck_ids=source_ids,
            source_deck_id=source_ids[0] if source_ids else None,
        )

    async def _section_rows(self, stmt) -> list[models.DeckKanji]:
        stmt = stmt.options(
            selectinload(models.DeckKanji.vocab), selectinload(models.DeckKanji.kanji)
        ).order_by(models.DeckKanji.position)
        return list(await self._session.scalars(stmt))

    async def _source_readable(self, deck: models.Deck, source: models.Deck) -> bool:
        """Whether the custom deck's owner may still read this source.

        Checked against the *owner*, not whoever is looking: a teacher's
        custom deck shared with a class shows the teacher's sources. A deck
        that was shared with the owner's class and no longer is (or whose class
        the owner left) stops contributing, and comes back if shared again.
        """
        if source.kind is DeckKind.library:
            return True
        if deck.owner_id is None:
            return False
        if source.owner_id == deck.owner_id:
            return True
        return await self.is_shared_with(source, deck.owner_id)

    def _to_entry(
        self, row: models.DeckKanji, items: list[models.VocabItem], deck_public: str
    ) -> KanjiEntry:
        kanji = row.kanji
        character = kanji.character if kanji is not None else ""
        return KanjiEntry(
            kanji=character,
            kana=kanji is None,
            # The deck's own data where it has some, else the shared row's.
            kunyomi=list(_own(row.kunyomi, kanji.kunyomi if kanji else None) or []),
            onyomi=list(_own(row.onyomi, kanji.onyomi if kanji else None) or []),
            meanings=dict(_own(row.meanings, kanji.meanings if kanji else None) or {}),
            lesson=row.lesson.key if row.lesson is not None else None,
            vocab=[self._to_domain_vocab(item, character, deck_public) for item in items],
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

    # -- sources ---------------------------------------------------------
    async def sources_of(self, deck: models.Deck) -> list[models.Deck]:
        """A custom deck's sources, in order."""
        stmt = (
            select(models.Deck)
            .join(models.deck_sources, models.deck_sources.c.source_deck_id == models.Deck.id)
            .where(models.deck_sources.c.deck_id == deck.id)
            .order_by(models.deck_sources.c.position)
        )
        return list(await self._session.scalars(stmt))

    async def set_sources(self, deck: models.Deck, sources: list[models.Deck]) -> None:
        """Make these the deck's sources, in this order.

        Changes only what differs. Removing every row and inserting them again
        would also work — the trigger that deletes a source-less custom deck
        waits for the commit — but there is no reason to churn the rows.
        """
        wanted = {source.id: position for position, source in enumerate(sources)}
        current = dict(
            (
                await self._session.execute(
                    select(models.deck_sources.c.source_deck_id, models.deck_sources.c.position).where(
                        models.deck_sources.c.deck_id == deck.id
                    )
                )
            ).all()
        )
        gone = [source_id for source_id in current if source_id not in wanted]
        if gone:
            await self._session.execute(
                delete(models.deck_sources).where(
                    models.deck_sources.c.deck_id == deck.id,
                    models.deck_sources.c.source_deck_id.in_(gone),
                )
            )
        for source_id, position in wanted.items():
            if source_id not in current:
                await self._session.execute(
                    models.deck_sources.insert().values(
                        deck_id=deck.id, source_deck_id=source_id, position=position
                    )
                )
            elif current[source_id] != position:
                await self._session.execute(
                    update(models.deck_sources)
                    .where(
                        models.deck_sources.c.deck_id == deck.id,
                        models.deck_sources.c.source_deck_id == source_id,
                    )
                    .values(position=position)
                )
        await self._session.flush()

    # -- listing ---------------------------------------------------------
    async def metas(self, owner_id: uuid.UUID | None) -> list[DeckMeta]:
        """Deck summaries with counts, without loading any vocabulary."""
        decks = await self.visible_decks(owner_id)
        if not decks:
            return []

        content_ids = [d.id for d in decks if d.kind in models.CONTENT_KINDS]
        counts: dict[uuid.UUID, tuple[int, int]] = {}

        if content_ids:
            # `count(distinct kanji_id)` skips the kana section's null, so it
            # is never counted as a kanji; its words are.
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
        sources: dict[uuid.UUID, list[str]] = {}
        if custom:
            counts.update(await self._custom_counts([d.id for d in custom]))
            sources = await self._source_publics([d.id for d in custom])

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
            source_ids = sources.get(deck.id, [])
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
                    source_deck_ids=source_ids,
                    source_deck_id=source_ids[0] if source_ids else None,
                    lesson_count=lesson_counts.get(deck.id, 0),
                    release=deck.kb_release,
                )
            )
        return metas

    async def _custom_counts(self, deck_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
        """Kanji and word counts for custom decks, in one query.

        Counted the way ``load`` merges: a kanji taken from two sources is one
        kanji, and a KanjiBase word two courses share is one word.
        """
        sources = models.deck_sources.c
        selected_entries = (
            select(models.deck_selected_entries.c.deck_kanji_id)
            .where(models.deck_selected_entries.c.deck_id == sources.deck_id)
            .scalar_subquery()
        )
        selected_vocab = (
            select(models.deck_selected_vocab.c.vocab_item_id)
            .where(models.deck_selected_vocab.c.deck_id == sources.deck_id)
            .scalar_subquery()
        )
        word_key = func.coalesce(models.VocabItem.kb_entity_id, cast(models.VocabItem.id, String))
        stmt = (
            select(
                sources.deck_id,
                func.count(func.distinct(models.DeckKanji.kanji_id)),
                func.count(func.distinct(word_key)),
            )
            .select_from(models.deck_sources)
            .join(models.DeckKanji, models.DeckKanji.deck_id == sources.source_deck_id)
            .join(models.VocabItem, models.VocabItem.deck_kanji_id == models.DeckKanji.id)
            .where(
                sources.deck_id.in_(deck_ids),
                or_(
                    models.DeckKanji.id.in_(selected_entries),
                    models.VocabItem.id.in_(selected_vocab),
                ),
            )
            .group_by(sources.deck_id)
        )
        return {
            deck_id: (kanji_count, vocab_count)
            for deck_id, kanji_count, vocab_count in await self._session.execute(stmt)
        }

    async def _source_publics(self, deck_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
        """Each custom deck's sources as public ids, in order."""
        stmt = (
            select(models.deck_sources.c.deck_id, models.Deck.id, models.Deck.slug)
            .join(models.Deck, models.Deck.id == models.deck_sources.c.source_deck_id)
            .where(models.deck_sources.c.deck_id.in_(deck_ids))
            .order_by(models.deck_sources.c.deck_id, models.deck_sources.c.position)
        )
        out: dict[uuid.UUID, list[str]] = defaultdict(list)
        for deck_id, source_id, slug in await self._session.execute(stmt):
            out[deck_id].append(slug or str(source_id))
        return out

    # -- writing ---------------------------------------------------------
    async def ensure_kanji(self, characters: list[str]) -> dict[str, int]:
        """Ids for these kanji, inserting the ones that are missing.

        Never changes an existing row: the shared kanji rows are KanjiBase's,
        written only by the library sync. A personal deck's own readings and
        meanings go on its ``DeckKanji`` instead. (This used to overwrite the
        shared readings, so one person's import changed the library for
        everyone.)
        """
        existing = {
            row.character: row
            for row in await self._session.scalars(
                select(models.Kanji).where(models.Kanji.character.in_(characters))
            )
        }
        for character in characters:
            if character not in existing:
                row = models.Kanji(character=character, kunyomi=[], onyomi=[], meanings={})
                self._session.add(row)
                existing[character] = row
        await self._session.flush()
        return {character: row.id for character, row in existing.items()}

    async def write_deck_content(
        self, parsed: ParsedDeck, *, owner_id: uuid.UUID, primary_language: str = "cs"
    ) -> models.Deck:
        """Create a user's personal deck from a parsed document.

        A new deck every time, so imports never collide between accounts or
        overwrite one another. Library decks are not written here: they are
        synced from KanjiBase by ``LibraryRepository``, in place.

        The document's readings and meaning for a kanji are the deck's own.
        Where it gives none, or the importer chose KanjiBase's, the deck keeps
        none and shows the shared (KanjiBase) ones, following later syncs.
        Words copied from the library keep their KanjiBase id and meanings.
        """
        deck = models.Deck(
            slug=None,
            title=parsed.title,
            kind=DeckKind.personal,
            owner_id=owner_id,
        )
        self._session.add(deck)
        await self._session.flush()

        kanji_ids = await self.ensure_kanji(
            [entry.character for entry in parsed.entries if not entry.kana]
        )

        # The kana section goes last, whatever the document's order.
        ordered = [entry for entry in parsed.entries if not entry.kana] + [
            entry for entry in parsed.entries if entry.kana
        ]
        for position, entry in enumerate(ordered):
            own_readings = bool(entry.kunyomi or entry.onyomi) and not (
                entry.kana or entry.library_readings
            )
            meanings = entry.meanings or ({primary_language: entry.imi} if entry.imi else {})
            own_meaning = bool(meanings) and not (entry.kana or entry.library_meaning)
            deck_kanji = models.DeckKanji(
                deck_id=deck.id,
                kanji_id=None if entry.kana else kanji_ids[entry.character],
                position=position,
                kunyomi=list(entry.kunyomi) if own_readings else None,
                onyomi=list(entry.onyomi) if own_readings else None,
                meanings=dict(meanings) if own_meaning else None,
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
                        kb_entity_id=item.kb_entity_id,
                        meanings=dict(item.meanings),
                        labels=list(item.labels),
                    )
                )
        await self._session.flush()
        return deck

    async def create_custom(
        self, *, owner_id: uuid.UUID, title: str, sources: list[models.Deck]
    ) -> models.Deck:
        deck = models.Deck(title=title, kind=DeckKind.custom, owner_id=owner_id)
        self._session.add(deck)
        await self._session.flush()
        await self.set_sources(deck, sources)
        return deck

    async def set_selection(
        self, deck: models.Deck, *, entry_ids: list[int], vocab_ids: list[uuid.UUID]
    ) -> None:
        await self._session.execute(
            delete(models.deck_selected_entries).where(
                models.deck_selected_entries.c.deck_id == deck.id
            )
        )
        await self._session.execute(
            delete(models.deck_selected_vocab).where(
                models.deck_selected_vocab.c.deck_id == deck.id
            )
        )
        if entry_ids:
            await self._session.execute(
                models.deck_selected_entries.insert(),
                [{"deck_id": deck.id, "deck_kanji_id": value} for value in entry_ids],
            )
        if vocab_ids:
            await self._session.execute(
                models.deck_selected_vocab.insert(),
                [{"deck_id": deck.id, "vocab_item_id": value} for value in vocab_ids],
            )
        await self._session.flush()

    async def get_selection(self, deck: models.Deck) -> list[SourceSelection]:
        """The stored selections, per source and in source order.

        Whole sections are given as kanji characters, ``""`` for the kana
        section; single words as vocab UUIDs.
        """
        sources = await self.sources_of(deck)
        by_source = {source.id: SourceSelection(public_id(source), [], []) for source in sources}
        sections = await self._session.execute(
            select(models.DeckKanji.deck_id, models.Kanji.character)
            .join(
                models.deck_selected_entries,
                models.deck_selected_entries.c.deck_kanji_id == models.DeckKanji.id,
            )
            .outerjoin(models.Kanji, models.Kanji.id == models.DeckKanji.kanji_id)
            .where(models.deck_selected_entries.c.deck_id == deck.id)
            .order_by(models.DeckKanji.position)
        )
        for source_id, character in sections:
            if source_id in by_source:
                by_source[source_id].kanji.append(character or "")
        words = await self._session.execute(
            select(models.DeckKanji.deck_id, models.VocabItem.id)
            .join(models.VocabItem, models.VocabItem.deck_kanji_id == models.DeckKanji.id)
            .join(
                models.deck_selected_vocab,
                models.deck_selected_vocab.c.vocab_item_id == models.VocabItem.id,
            )
            .where(models.deck_selected_vocab.c.deck_id == deck.id)
            .order_by(models.DeckKanji.position, models.VocabItem.position)
        )
        for source_id, vocab_id in words:
            if source_id in by_source:
                by_source[source_id].vocab_ids.append(str(vocab_id))
        return [by_source[source.id] for source in sources]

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
    async def sections_in_deck(self, deck: models.Deck, characters: list[str]) -> dict[str, int]:
        """Map kanji characters to this deck's section ids, for the ones it has.

        ``""`` stands for the deck's kana section.
        """
        stmt = (
            select(models.Kanji.character, models.DeckKanji.id)
            .select_from(models.DeckKanji)
            .outerjoin(models.Kanji, models.Kanji.id == models.DeckKanji.kanji_id)
            .where(models.DeckKanji.deck_id == deck.id)
        )
        wanted = set(characters)
        return {
            character or "": section_id
            for character, section_id in await self._session.execute(stmt)
            if (character or "") in wanted
        }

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

    # -- the library, for matching an import -----------------------------
    async def library_kanji(self, characters: list[str]) -> dict[str, LibraryKanji]:
        """What the synced library knows about these kanji.

        The readings and meaning are the shared row's, which is KanjiBase's.
        The words are every course's for that kanji, oldest course first, each
        KanjiBase word once. Archived courses are left out.
        """
        if not characters:
            return {}
        stmt = (
            select(models.DeckKanji, models.Deck.title)
            .join(models.Deck, models.Deck.id == models.DeckKanji.deck_id)
            .join(models.Kanji, models.Kanji.id == models.DeckKanji.kanji_id)
            .where(
                models.Deck.kind == DeckKind.library,
                models.Deck.archived_at.is_(None),
                models.Kanji.character.in_(characters),
            )
            .options(selectinload(models.DeckKanji.vocab), selectinload(models.DeckKanji.kanji))
            .order_by(models.Deck.created_at, models.DeckKanji.position)
        )
        found: dict[str, LibraryKanji] = {}
        for row, course in await self._session.execute(stmt):
            kanji = row.kanji
            if kanji is None:
                continue
            match = found.setdefault(
                kanji.character,
                LibraryKanji(
                    kunyomi=list(kanji.kunyomi or []),
                    onyomi=list(kanji.onyomi or []),
                    meanings=dict(kanji.meanings or {}),
                    courses=[],
                    words=[],
                ),
            )
            if course not in match.courses:
                match.courses.append(course)
            seen = {word.kb_entity_id or str(word.id) for word in match.words}
            for word in row.vocab:
                key = word.kb_entity_id or str(word.id)
                if key not in seen:
                    seen.add(key)
                    match.words.append(word)
        return found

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
        """Every kanji the library teaches, with its (kunyomi, onyomi) readings.

        The library only, like ``library_vocab`` and like the device, which
        reads from the library deck it has downloaded: a kanji that only a
        personal deck brought in is unknown to everyone else's Reader.
        """
        stmt = (
            select(models.Kanji.character, models.Kanji.kunyomi, models.Kanji.onyomi)
            .join(models.DeckKanji, models.DeckKanji.kanji_id == models.Kanji.id)
            .join(models.Deck, models.Deck.id == models.DeckKanji.deck_id)
            .where(models.Deck.kind == DeckKind.library, models.Deck.archived_at.is_(None))
            .distinct()
        )
        return {
            character: (list(kunyomi or []), list(onyomi or []))
            for character, kunyomi, onyomi in await self._session.execute(stmt)
        }


@dataclass
class LibraryKanji:
    """One kanji as the synced library has it."""

    kunyomi: list[str]
    onyomi: list[str]
    meanings: dict[str, str]
    #: Titles of the courses that teach it.
    courses: list[str]
    words: list[models.VocabItem]


@dataclass
class SourceSelection:
    """What a custom deck takes from one of its sources."""

    #: The source's public id.
    deck_id: str
    #: Whole sections, as kanji characters; ``""`` is the kana section.
    kanji: list[str]
    #: Single words, as vocab UUIDs.
    vocab_ids: list[str]


def _own(value, shared):
    """A deck's own value where it has one (an empty list counts), else the shared one."""
    return value if value is not None else shared


def _entry_order(row: models.DeckKanji) -> tuple[bool, int]:
    """Position order, with the kana section always last."""
    return (row.kanji_id is None, row.position)
