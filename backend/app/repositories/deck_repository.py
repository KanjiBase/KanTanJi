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

from app.core.config import get_settings
from app.db import models
from app.db.models import DeckKind
from app.models.deck import Deck, DeckMeta, Example, KanjiEntry, Lesson, RubySegment, VocabItem
from app.repositories.kanji_rows import ensure_kanji_rows
from app.services.deck_io import ParsedDeck, ParsedLesson, ParsedVocab
from app.services.furigana import parse_tango
from app.services.kana import is_kanji, to_hiragana

logger = logging.getLogger(__name__)


def _as_uuid(value: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return None


def _languages(decks: list[models.Deck]) -> list[str]:
    """Every language these courses have coverage in: the primary one, which the
    courses are written in, then the others in KanjiBase's order."""
    primary = get_settings().library_primary_language
    found = dict.fromkeys(item["language"] for deck in decks for item in deck.coverage or [])
    return sorted(found, key=lambda language: language != primary)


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

    async def by_id(self, deck_id: uuid.UUID) -> models.Deck:
        return await self._session.get_one(models.Deck, deck_id)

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

    async def unknown_lessons(self, deck: models.Deck, keys: list[str]) -> list[str]:
        """Those of ``keys`` that are not lessons of the deck."""
        known = set(
            await self._session.scalars(
                select(models.DeckLesson.key).where(models.DeckLesson.deck_id == deck.id)
            )
        )
        return [key for key in keys if key not in known]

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
            self._to_entry(row, row.vocab, deck_public, library=deck.kind is DeckKind.library)
            for row in sorted(rows, key=_entry_order)
            if row.vocab
        ]

        # Lessons belong to the deck: a course's, or a personal deck's own. A
        # custom deck built from one keeps its words' lesson keys (so it can
        # still be filtered) but is itself one list, so it reports no lessons.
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
            Lesson(key=row.key, name=row.name, names=dict(row.names or {}), kanji=by_lesson.get(row.key, []))
            for row in lesson_rows
        ]
        return Deck(
            id=deck_public,
            db_id=deck.id,
            title=deck.title,
            entries=entries,
            lessons=lessons,
            release=deck.kb_release,
            titles=dict(deck.titles or {}),
            coverage=list(deck.coverage or []),
            languages=_languages([deck]),
            is_custom=deck.kind is not DeckKind.library,
            kind=deck.kind.value,
        )

    async def _load_custom(self, deck: models.Deck) -> Deck:
        sources = await self.sources_of(deck)
        readable = [source for source in sources if await self._source_readable(deck, source)]
        order = {source.id: index for index, source in enumerate(readable)}
        publics = {source.id: public_id(source) for source in readable}
        library = {source.id for source in readable if source.kind is DeckKind.library}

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
            entry = self._to_entry(row, fresh, publics[row.deck_id], library=row.deck_id in library)
            existing = merged.get(entry.kanji)
            if existing is None:
                merged[entry.kanji] = entry
            else:
                existing.vocab.extend(entry.vocab)
        entries = sorted(merged.values(), key=lambda entry: entry.kana)
        lessons = await self._apply_custom_lessons(deck, entries)

        source_ids = [publics.get(source.id) or public_id(source) for source in sources]
        return Deck(
            id=public_id(deck),
            db_id=deck.id,
            title=deck.title,
            entries=entries,
            lessons=lessons,
            is_custom=True,
            kind=deck.kind.value,
            source_deck_ids=source_ids,
            source_deck_id=source_ids[0] if source_ids else None,
            languages=_languages(readable),
        )

    async def _apply_custom_lessons(self, deck: models.Deck, entries: list[KanjiEntry]) -> list[Lesson]:
        """Put a custom deck's entries into its own lessons, if it has any.

        Its own lessons replace its sources': every kanji is in the lesson the
        builder put it in, every word without kanji likewise, and the rest in
        none. A deck without lessons of its own keeps its sources' lesson keys
        on its words — not offered as lessons, but the look-alike options still
        prefer words from the same lesson of a course.
        """
        rows = await self.lesson_rows(deck)
        if not rows:
            return []
        kanji_lessons, word_lessons = await self._custom_lesson_members(deck)
        by_lesson: dict[str, list[str]] = defaultdict(list)
        for entry in entries:
            if entry.kana:
                entry.lesson = None
                for item in entry.vocab:
                    item.lesson = word_lessons.get(item.id)
                continue
            entry.lesson = kanji_lessons.get(entry.kanji)
            for item in entry.vocab:
                item.lesson = None
            if entry.lesson is not None:
                by_lesson[entry.lesson].append(entry.kanji)
        return [Lesson(key=row.key, name=row.name, kanji=by_lesson.get(row.key, [])) for row in rows]

    async def _custom_lesson_members(self, deck: models.Deck) -> tuple[dict[str, str], dict[str, str]]:
        """A custom deck's kanji (by character) and words without kanji (by id), each with its lesson key."""
        kanji_links = models.deck_lesson_kanji.c
        kanji = await self._session.execute(
            select(models.Kanji.character, models.DeckLesson.key)
            .select_from(models.deck_lesson_kanji)
            .join(models.Kanji, models.Kanji.id == kanji_links.kanji_id)
            .join(models.DeckLesson, models.DeckLesson.id == kanji_links.lesson_id)
            .where(kanji_links.deck_id == deck.id)
        )
        word_links = models.deck_lesson_vocab.c
        words = await self._session.execute(
            select(word_links.vocab_item_id, models.DeckLesson.key)
            .select_from(models.deck_lesson_vocab)
            .join(models.DeckLesson, models.DeckLesson.id == word_links.lesson_id)
            .where(word_links.deck_id == deck.id)
        )
        return dict(kanji.all()), {str(word_id): key for word_id, key in words}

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
        self, row: models.DeckKanji, items: list[models.VocabItem], deck_public: str, *, library: bool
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
            # KanjiBase's, from the shared row: a deck never keeps its own.
            tags=list(kanji.tags or []) if kanji is not None else [],
            notes=dict(kanji.notes or {}) if kanji is not None else {},
            lesson=row.lesson.key if row.lesson is not None else None,
            vocab=[self._to_domain_vocab(item, character, deck_public, library=library) for item in items],
        )

    @staticmethod
    def _to_domain_vocab(item: models.VocabItem, kanji: str, deck_id: str, *, library: bool) -> VocabItem:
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
            library=library,
            kb_entity_id=item.kb_entity_id,
            lesson=item.lesson.key if item.lesson is not None else None,
            level=item.level or 0,
            notes=dict(item.notes or {}),
            examples=[_example(example) for example in item.examples or []],
            furigana_auto=item.furigana_auto,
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

    async def languages_of(self, deck: models.Deck) -> list[str]:
        """The languages of the course, or of the courses a custom deck is built from."""
        return _languages([deck] if deck.kind in models.CONTENT_KINDS else await self.sources_of(deck))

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

        # Any deck's: a course's, a personal deck's, or a custom deck's own.
        stmt = (
            select(models.DeckLesson.deck_id, func.count(models.DeckLesson.id))
            .where(models.DeckLesson.deck_id.in_([deck.id for deck in decks]))
            .group_by(models.DeckLesson.deck_id)
        )
        lesson_counts: dict[uuid.UUID, int] = dict(
            (row[0], row[1]) for row in await self._session.execute(stmt)
        )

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
                    titles=dict(deck.titles or {}),
                    coverage=list(deck.coverage or []),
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
        rows = await ensure_kanji_rows(self._session, characters)
        return {character: row.id for character, row in rows.items()}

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
        The document's lessons become the deck's.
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
        lessons = await self._write_lessons(deck, parsed.lessons, existing={})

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
                lesson=lessons.get(entry.lesson) if entry.lesson else None,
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
                        notes=dict(item.notes),
                        furigana_auto=item.furigana_auto,
                        lesson=lessons.get(item.lesson) if entry.kana and item.lesson else None,
                    )
                )
        await self._session.flush()
        return deck

    async def _write_lessons(
        self,
        deck: models.Deck,
        lessons: list[ParsedLesson],
        *,
        existing: dict[str, models.DeckLesson],
    ) -> dict[str, models.DeckLesson]:
        """The given lessons as the deck's rows, by their reference.

        A reference that is one of ``existing``'s keys keeps that row (renamed
        and moved as needed), so homework set on the lesson still finds it.
        Every other lesson is new and gets a key of its own. Rows of
        ``existing`` the document no longer has are deleted; their kanji and
        words are then in no lesson.
        """
        rows: dict[str, models.DeckLesson] = {}
        for position, lesson in enumerate(lessons):
            row = existing.get(lesson.ref)
            if row is None or row in rows.values():
                row = models.DeckLesson(deck_id=deck.id, key=uuid.uuid4().hex[:12])
                self._session.add(row)
            row.name = lesson.name
            row.position = position
            rows[lesson.ref] = row
        gone = [row.id for row in existing.values() if row not in rows.values()]
        if gone:
            await self._session.execute(delete(models.DeckLesson).where(models.DeckLesson.id.in_(gone)))
        await self._session.flush()
        return rows

    # -- the deck editor ----------------------------------------------------
    async def editor_rows(self, deck: models.Deck) -> list[EditorEntry]:
        """A content deck's sections as stored, for the deck editor.

        Unlike ``load``, the deck's own readings and meaning are not resolved
        against the shared kanji row: the editor has to know whether the deck
        keeps its own (and may edit them) or follows KanjiBase's.
        """
        rows = list(
            await self._session.scalars(
                select(models.DeckKanji)
                .where(models.DeckKanji.deck_id == deck.id)
                .options(selectinload(models.DeckKanji.kanji), selectinload(models.DeckKanji.vocab))
                .order_by(models.DeckKanji.position, models.DeckKanji.id)
            )
        )
        entries = [
            EditorEntry(
                character=row.kanji.character if row.kanji is not None else "",
                kunyomi=row.kunyomi,
                onyomi=row.onyomi,
                meanings=row.meanings,
                words=sorted(row.vocab, key=lambda item: (item.position, str(item.id))),
                lesson=row.lesson.key if row.lesson is not None else None,
            )
            for row in rows
        ]
        # The kana section last, as everywhere else.
        return [e for e in entries if e.character] + [e for e in entries if not e.character]

    async def lesson_rows(self, deck: models.Deck) -> list[models.DeckLesson]:
        return list(
            await self._session.scalars(
                select(models.DeckLesson)
                .where(models.DeckLesson.deck_id == deck.id)
                .order_by(models.DeckLesson.position, models.DeckLesson.id)
            )
        )

    async def create_personal(self, deck_id: uuid.UUID, title: str, owner_id: uuid.UUID) -> models.Deck:
        deck = models.Deck(id=deck_id, slug=None, title=title, kind=DeckKind.personal, owner_id=owner_id)
        self._session.add(deck)
        await self._session.flush()
        return deck

    async def own_words(self, owner_id: uuid.UUID) -> dict[tuple[str, str], str]:
        """The words in the user's imported decks, by how they are written and
        read (in hiragana), with the id answers about them name."""
        word = models.VocabItem
        rows = await self._session.execute(
            select(word.surface, word.reading, word.kb_entity_id, word.id)
            .join(models.DeckKanji, word.deck_kanji_id == models.DeckKanji.id)
            .join(models.Deck, models.DeckKanji.deck_id == models.Deck.id)
            .where(models.Deck.owner_id == owner_id, models.Deck.kind == DeckKind.personal)
            .order_by(models.Deck.created_at.desc(), word.id)
        )
        return {(surface, to_hiragana(reading)): entity_id or str(row_id) for surface, reading, entity_id, row_id in rows}

    async def has_word(self, deck: models.Deck, surface: str, reading: str) -> bool:
        stmt = (
            select(models.VocabItem.id)
            .join(models.DeckKanji, models.VocabItem.deck_kanji_id == models.DeckKanji.id)
            .where(
                models.DeckKanji.deck_id == deck.id,
                models.VocabItem.surface == surface,
                models.VocabItem.reading == reading,
            )
            .limit(1)
        )
        return await self._session.scalar(stmt) is not None

    async def append_word(self, deck: models.Deck, word: ParsedVocab) -> uuid.UUID:
        """Add a word at the end of the section of one of its kanji.

        The first of them the deck already has a section for, else its first
        kanji in a new section; without any, the kana section. The id is made
        here and never by a device: it names the word in everybody's answers,
        so one chosen to equal another word's name could take those over.
        """
        word_id = uuid.uuid4()
        characters = list(dict.fromkeys(char for char in word.surface if is_kanji(char)))
        sections = {
            character: section
            for section, character in await self._session.execute(
                select(models.DeckKanji, models.Kanji.character)
                .outerjoin(models.Kanji, models.Kanji.id == models.DeckKanji.kanji_id)
                .where(models.DeckKanji.deck_id == deck.id)
            )
        }
        home = next((char for char in characters if char in sections), next(iter(characters), None))
        section = sections.get(home)
        if section is None:
            section = models.DeckKanji(
                deck_id=deck.id,
                kanji_id=None if home is None else (await self.ensure_kanji([home]))[home],
                position=max((one.position for one in sections.values()), default=-1) + 1,
                vocab=[],
            )
            self._session.add(section)
            await self._session.flush()
        last = await self._session.scalar(
            select(func.max(models.VocabItem.position)).where(models.VocabItem.deck_kanji_id == section.id)
        )
        self._session.add(
            models.VocabItem(
                id=word_id,
                deck_kanji_id=section.id,
                position=0 if last is None else last + 1,
                tango_raw=word.tango_raw,
                surface=word.surface,
                reading=word.reading,
                imi=word.imi,
                segments=word.segments,
                kb_entity_id=word.kb_entity_id,
                meanings=dict(word.meanings),
                labels=list(word.labels),
                notes=dict(word.notes),
                furigana_auto=word.furigana_auto,
            )
        )
        await self._session.flush()
        return word_id

    async def update_deck_content(
        self,
        deck: models.Deck,
        parsed: ParsedDeck,
        *,
        primary_language: str = "cs",
        removable: set[str] | None = None,
    ) -> dict[str, int]:
        """Bring a personal deck in line with an edited document, in place.

        Rows are matched, not replaced: a section by its kanji (the kana section
        by having none), a word by the id the editor sent back. That keeps every
        word's id, so custom decks built on this deck, homework practising it
        and practice waiting on a device to sync all stay valid. New words get
        new rows; sections and words the document no longer has are deleted
        (and drop out of custom decks by cascade).

        The rules for the deck's own readings and meaning are those of
        ``write_deck_content``. With ``removable``, only those words (by id) are
        deleted for being left out. Lessons are matched by key like words by id
        (``_write_lessons``). A word's meanings per language are the document's.
        """
        sections = {
            row.kanji_id: row
            for row in await self._session.scalars(
                select(models.DeckKanji).where(models.DeckKanji.deck_id == deck.id)
            )
        }
        words = {
            row.id: row
            for row in await self._session.scalars(
                select(models.VocabItem)
                .join(models.DeckKanji, models.VocabItem.deck_kanji_id == models.DeckKanji.id)
                .where(models.DeckKanji.deck_id == deck.id)
            )
        }
        kanji_ids = await self.ensure_kanji([e.character for e in parsed.entries if not e.kana])
        ordered = [e for e in parsed.entries if not e.kana] + [e for e in parsed.entries if e.kana]
        lessons = await self._write_lessons(
            deck, parsed.lessons, existing={row.key: row for row in await self.lesson_rows(deck)}
        )

        kept_sections: set[int] = set()
        kept_words: set[uuid.UUID] = set()
        counts = {"added": 0, "updated": 0, "removed": 0, "kanji": 0}
        for position, entry in enumerate(ordered):
            kanji_id = None if entry.kana else kanji_ids[entry.character]
            section = sections.get(kanji_id)
            if section is None:
                section = models.DeckKanji(deck_id=deck.id, kanji_id=kanji_id, vocab=[])
                self._session.add(section)
                await self._session.flush()
            own_readings = bool(entry.kunyomi or entry.onyomi) and not (entry.kana or entry.library_readings)
            meanings = entry.meanings or ({primary_language: entry.imi} if entry.imi else {})
            own_meaning = bool(meanings) and not (entry.kana or entry.library_meaning)
            section_before = (section.kunyomi, section.onyomi, section.meanings, section.lesson)
            section.position = position
            section.kunyomi = list(entry.kunyomi) if own_readings else None
            section.onyomi = list(entry.onyomi) if own_readings else None
            section.meanings = dict(meanings) if own_meaning else None
            section.lesson = lessons.get(entry.lesson) if entry.lesson else None
            if section.id in {row.id for row in sections.values()} and section_before != (
                section.kunyomi,
                section.onyomi,
                section.meanings,
                section.lesson,
            ):
                counts["kanji"] += 1
            kept_sections.add(section.id)

            for word_position, item in enumerate(entry.vocab):
                word_lesson = lessons.get(item.lesson) if entry.kana and item.lesson else None
                word_id = _as_uuid(item.id)
                row = words.get(word_id) if word_id else None
                if row is None or row.id in kept_words:
                    self._session.add(
                        models.VocabItem(
                            deck_kanji_id=section.id,
                            position=word_position,
                            tango_raw=item.tango_raw,
                            surface=item.surface,
                            reading=item.reading,
                            imi=item.imi,
                            segments=item.segments,
                            kb_entity_id=item.kb_entity_id,
                            meanings=dict(item.meanings),
                            labels=list(item.labels),
                            lesson=word_lesson,
                        )
                    )
                    counts["added"] += 1
                    continue
                kept_words.add(row.id)
                before = (
                    row.deck_kanji_id,
                    row.position,
                    row.tango_raw,
                    row.imi,
                    dict(row.meanings or {}),
                    list(row.labels or []),
                    row.lesson,
                )
                if row.tango_raw != item.tango_raw:
                    # Another word now: no longer the KanjiBase one it was copied from.
                    row.kb_entity_id = None
                row.deck_kanji_id = section.id
                row.position = word_position
                row.tango_raw = item.tango_raw
                row.surface = item.surface
                row.reading = item.reading
                row.segments = item.segments
                # The editor sends a word's meanings per language whenever it
                # has any (both languages of one copied from KanjiBase, too).
                row.meanings = dict(item.meanings)
                row.imi = item.imi
                row.labels = list(item.labels)
                row.lesson = word_lesson
                after = (
                    row.deck_kanji_id,
                    row.position,
                    row.tango_raw,
                    row.imi,
                    dict(row.meanings),
                    list(row.labels),
                    row.lesson,
                )
                counts["updated"] += int(before != after)

        if removable is not None:
            for row in words.values():
                if row.id not in kept_words and str(row.id) not in removable:
                    kept_words.add(row.id)
                    kept_sections.add(row.deck_kanji_id)
        gone_words = [word_id for word_id in words if word_id not in kept_words]
        if gone_words:
            await self._session.execute(delete(models.VocabItem).where(models.VocabItem.id.in_(gone_words)))
        gone_sections = [row.id for row in sections.values() if row.id not in kept_sections]
        if gone_sections:
            await self._session.execute(delete(models.DeckKanji).where(models.DeckKanji.id.in_(gone_sections)))
        counts["removed"] = len(gone_words)
        await self._session.flush()
        return counts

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

    async def set_custom_lessons(
        self, deck: models.Deck, lessons: list[CustomLesson], *, loaded: Deck
    ) -> None:
        """A custom deck's own lessons and what is in each, replacing the old.

        Lessons are matched by key like a personal deck's (``_write_lessons``):
        a lesson keeps its key, so homework set on it still finds it; a key the
        deck has no lesson with makes a new one. Members are kanji characters
        and ids of words without kanji; those ``loaded`` (the deck as it now
        is) lacks are dropped, and a member listed in two lessons stays in the
        first.
        """
        rows = await self._write_lessons(
            deck,
            [ParsedLesson(ref=lesson.key, name=lesson.name) for lesson in lessons],
            existing={row.key: row for row in await self.lesson_rows(deck)},
        )
        for table in (models.deck_lesson_kanji, models.deck_lesson_vocab):
            await self._session.execute(delete(table).where(table.c.deck_id == deck.id))

        kanji_ids = {
            character: kanji_id
            for character, kanji_id in await self._session.execute(
                select(models.Kanji.character, models.Kanji.id).where(
                    models.Kanji.character.in_([e.kanji for e in loaded.entries if not e.kana])
                )
            )
        }
        word_ids = {item.id for entry in loaded.entries if entry.kana for item in entry.vocab}
        kanji_rows: dict[int, int] = {}
        word_rows: dict[str, int] = {}
        for lesson in lessons:
            lesson_id = rows[lesson.key].id
            for character in lesson.kanji:
                kanji_id = kanji_ids.get(character)
                if kanji_id is not None:
                    kanji_rows.setdefault(kanji_id, lesson_id)
            for word_id in lesson.vocab_ids:
                if word_id in word_ids:
                    word_rows.setdefault(word_id, lesson_id)
        if kanji_rows:
            await self._session.execute(
                models.deck_lesson_kanji.insert(),
                [
                    {"deck_id": deck.id, "kanji_id": kanji_id, "lesson_id": lesson_id}
                    for kanji_id, lesson_id in kanji_rows.items()
                ],
            )
        if word_rows:
            await self._session.execute(
                models.deck_lesson_vocab.insert(),
                [
                    {"deck_id": deck.id, "vocab_item_id": uuid.UUID(word_id), "lesson_id": lesson_id}
                    for word_id, lesson_id in word_rows.items()
                ],
            )
        await self._session.flush()

    async def get_custom_lessons(self, deck: models.Deck) -> list[CustomLesson]:
        """A custom deck's own lessons, in order, with what the builder put in each.

        Members are as stored: a kanji or word since dropped from the deck
        (its source deleted, say) is still listed until the deck is saved.
        """
        rows = await self.lesson_rows(deck)
        if not rows:
            return []
        kanji_lessons, word_lessons = await self._custom_lesson_members(deck)
        lessons = {row.key: CustomLesson(key=row.key, name=row.name, kanji=[], vocab_ids=[]) for row in rows}
        for character, key in sorted(kanji_lessons.items()):
            lessons[key].kanji.append(character)
        for word_id, key in sorted(word_lessons.items()):
            lessons[key].vocab_ids.append(word_id)
        return list(lessons.values())

    async def usage(self, deck: models.Deck) -> DeckUsage:
        """What uses a deck, so deleting it can say what will stop working.

        Deleting cascades (or nulls) every one of these: the classes lose the
        deck; a custom deck loses it as a source (and the words it took from
        it), and one left with no source at all is deleted by a trigger;
        homework keeps its row but no deck; recorded answers keep their
        snapshot but no deck id.
        """
        classes = list(
            await self._session.scalars(
                select(models.Classroom.name)
                .join(models.deck_classrooms, models.deck_classrooms.c.classroom_id == models.Classroom.id)
                .where(models.deck_classrooms.c.deck_id == deck.id)
                .order_by(models.Classroom.name)
            )
        )
        links = models.deck_sources.c
        # How many sources each of them has: one alone dies with this deck.
        every = models.deck_sources.alias("every_source")
        source_count = (
            select(func.count())
            .select_from(every)
            .where(every.c.deck_id == models.Deck.id)
            .correlate(models.Deck)
            .scalar_subquery()
        )
        built = list(
            await self._session.execute(
                select(models.Deck.title, models.Deck.owner_id, source_count)
                .join(models.deck_sources, links.deck_id == models.Deck.id)
                .where(links.source_deck_id == deck.id)
                .order_by(models.Deck.title)
            )
        )
        mine = [(title, count > 1) for title, owner, count in built if owner == deck.owner_id]
        others = [count > 1 for _, owner, count in built if owner != deck.owner_id]
        homework = list(
            await self._session.scalars(
                select(models.Assignment.title)
                .where(
                    models.Assignment.id.in_(
                        select(models.Step.homework_id).where(models.Step.deck_id == deck.id)
                    )
                )
                .order_by(models.Assignment.title)
            )
        )
        answers = await self._session.scalar(
            select(func.count()).select_from(models.AnswerEvent).where(models.AnswerEvent.deck_id == deck.id)
        )
        return DeckUsage(
            classes=classes,
            custom_decks=[title for title, kept in mine if kept],
            custom_decks_deleted=[title for title, kept in mine if not kept],
            others_custom_decks=sum(1 for kept in others if kept),
            others_custom_decks_deleted=sum(1 for kept in others if not kept),
            homework=homework,
            answers=int(answers or 0),
        )

    async def delete(self, deck: models.Deck) -> None:
        """With the exercises on it in units; those in homework stay, for what was handed in."""
        await self._session.execute(
            delete(models.Step).where(models.Step.deck_id == deck.id, models.Step.unit_id.is_not(None))
        )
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
            self._to_domain_vocab(item, character, slug or str(deck_id), library=True)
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
class DeckUsage:
    """Everything that uses one deck (see ``DeckRepository.usage``)."""

    #: Names of the classes it is shared with.
    classes: list[str]
    #: Titles of the owner's own custom decks built from it and other decks:
    #: they lose its words.
    custom_decks: list[str]
    #: Titles of the owner's custom decks built from it alone: deleted with it.
    custom_decks_deleted: list[str]
    #: Custom decks of other people (students it was shared with): how many
    #: lose its words, and how many are deleted with it.
    others_custom_decks: int
    others_custom_decks_deleted: int
    #: Titles of homework that practises it.
    homework: list[str]
    #: Graded answers recorded against it, for the statistics.
    answers: int


@dataclass
class EditorEntry:
    """One section of a content deck, as the deck editor reads it."""

    #: The kanji; ``""`` for the kana section.
    character: str
    #: The deck's own data; ``None`` where it follows the shared (KanjiBase) row.
    kunyomi: list[str] | None
    onyomi: list[str] | None
    meanings: dict[str, str] | None
    words: list[models.VocabItem]
    #: The kanji's lesson key; ``None`` outside lessons (and for the kana
    #: section, whose words name their own).
    lesson: str | None = None


def _example(stored: dict) -> Example:
    text = stored["text"]
    return Example(text=text, segments=parse_tango(text), translations=stored.get("translations", {}))


def _as_uuid(value: str | None) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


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
class CustomLesson:
    """One of a custom deck's own lessons, as the deck builder sets it."""

    key: str
    name: str
    #: Its kanji, by character.
    kanji: list[str]
    #: Its words without kanji, by id.
    vocab_ids: list[str]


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
