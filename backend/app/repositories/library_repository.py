"""Writing KanjiBase courses into the library tables.

The one rule everything here serves: **a KanjiBase word maps to the same row
id on every sync.** Custom decks select words by row id, homework practises
them, and devices queue offline answers that name them. If a sync replaced the
rows — as the JSON import does — every content edit in KanjiBase would quietly
drop words from learners' custom decks and make their queued practice
unacceptable. So rows are updated in place, and only a word KanjiBase actually
removed is deleted.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.db.models import DeckKind
from app.services.furigana import parse_tango, reading_of, surface_of

#: Fixed forever: changing it would give every library word a new id.
WORD_NAMESPACE = uuid.UUID("7d3c1f0a-2b64-4e8c-9a51-0f6e2d9b4c17")


def word_row_id(deck_id: uuid.UUID, kb_entity_id: str) -> uuid.UUID:
    """The ``vocab_items.id`` of a KanjiBase word in one library deck.

    Derived rather than looked up, so it is the same on every sync and on every
    server. Per deck, because two courses teaching the same kanji each hold
    their own copy of its words (with their own importance levels).
    """
    return uuid.uuid5(WORD_NAMESPACE, f"{deck_id}:{kb_entity_id}")


def library_slug(collection_id: str) -> str:
    """Public id of the library deck mirroring a KanjiBase course."""
    return f"kb-{collection_id}"


@dataclass
class CourseResult:
    title: str
    created: bool = False
    words_added: int = 0
    words_updated: int = 0
    words_removed: int = 0
    kanji: int = 0
    lessons: int = 0
    notes: list[str] = field(default_factory=list)


class LibraryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def by_collection(self, collection_id: str) -> models.Deck | None:
        return await self._session.scalar(
            select(models.Deck).where(models.Deck.kb_collection_id == collection_id)
        )

    async def synced_decks(self) -> list[models.Deck]:
        stmt = select(models.Deck).where(models.Deck.kb_collection_id.is_not(None))
        return list(await self._session.scalars(stmt))

    async def archive_missing(self, keep: set[str]) -> list[str]:
        """Archive synced decks whose course left the catalogue; return their titles."""
        archived = []
        for deck in await self.synced_decks():
            if deck.kb_collection_id not in keep and deck.archived_at is None:
                deck.archived_at = datetime.now(timezone.utc)
                archived.append(deck.title)
        await self._session.flush()
        return archived

    async def apply_course(self, document: dict[str, Any], *, primary_language: str) -> CourseResult:
        """Bring one library deck exactly in line with a KanjiBase course document."""
        collection = document["collection"]
        result = CourseResult(title=collection["name"])

        deck = await self.by_collection(collection["id"])
        if deck is None:
            deck = models.Deck(
                slug=library_slug(collection["id"]),
                title=collection["name"],
                kind=DeckKind.library,
                kb_collection_id=collection["id"],
                lessons=[],
            )
            self._session.add(deck)
            await self._session.flush()
            result.created = True
        deck.title = collection["name"]
        deck.titles = dict(collection.get("names", {}))
        deck.coverage = list(document.get("coverage", []))
        deck.kb_release = document.get("release")
        deck.kb_revision_id = document.get("revision_id")
        deck.archived_at = None

        lesson_ids = await self._sync_lessons(deck, document.get("lessons", []))
        result.lessons = len(lesson_ids)

        kanji_rows = await self._sync_kanji(document.get("kanji", []))
        entries = await self._sync_entries(deck, document.get("kanji", []), kanji_rows, lesson_ids)
        result.kanji = len(entries)

        await self._sync_words(deck, document.get("kanji", []), entries, primary_language, result)
        await self._session.flush()
        return result

    # -- the parts -------------------------------------------------------
    async def _sync_lessons(self, deck: models.Deck, lessons: list[dict[str, Any]]) -> dict[str, int]:
        existing = {
            row.key: row
            for row in await self._session.scalars(
                select(models.DeckLesson).where(models.DeckLesson.deck_id == deck.id)
            )
        }
        wanted = set()
        for position, lesson in enumerate(lessons):
            key = str(lesson["key"])
            wanted.add(key)
            row = existing.get(key)
            if row is None:
                row = models.DeckLesson(deck_id=deck.id, key=key)
                self._session.add(row)
                existing[key] = row
            row.name = lesson.get("name") or key
            row.names = dict(lesson.get("names", {}))
            row.position = position
        await self._session.flush()
        gone = [row.id for key, row in existing.items() if key not in wanted]
        if gone:
            # Kanji in a removed lesson keep their place; ``lesson_id`` is
            # cleared by the foreign key, and the next lines reassign it.
            await self._session.execute(delete(models.DeckLesson).where(models.DeckLesson.id.in_(gone)))
        return {key: row.id for key, row in existing.items() if key in wanted}

    async def _sync_kanji(self, kanji: list[dict[str, Any]]) -> dict[str, models.Kanji]:
        chars = [entry["char"] for entry in kanji]
        rows = {
            row.character: row
            for row in await self._session.scalars(
                select(models.Kanji).where(models.Kanji.character.in_(chars))
            )
        }
        for entry in kanji:
            row = rows.get(entry["char"])
            if row is None:
                row = models.Kanji(character=entry["char"])
                self._session.add(row)
                rows[entry["char"]] = row
            # Kanji are shared by every deck, so the newest course to sync
            # sets their readings — they come from the same KanjiBase entry.
            row.kunyomi = list(entry.get("kunyomi", []))
            row.onyomi = list(entry.get("onyomi", []))
            row.meanings = dict(entry.get("meaning", {}))
            row.tags = list(entry.get("tags", []))
            row.notes = dict(entry.get("notes", {}))
        await self._session.flush()
        return rows

    async def _sync_entries(
        self,
        deck: models.Deck,
        kanji: list[dict[str, Any]],
        kanji_rows: dict[str, models.Kanji],
        lesson_ids: dict[str, int],
    ) -> dict[str, models.DeckKanji]:
        existing = {
            row.kanji_id: row
            for row in await self._session.scalars(
                select(models.DeckKanji).where(models.DeckKanji.deck_id == deck.id)
            )
        }
        by_char: dict[str, models.DeckKanji] = {}
        for position, entry in enumerate(kanji):
            kanji_row = kanji_rows[entry["char"]]
            row = existing.pop(kanji_row.id, None)
            if row is None:
                row = models.DeckKanji(deck_id=deck.id, kanji_id=kanji_row.id, vocab=[])
                self._session.add(row)
            row.position = position
            row.lesson_id = lesson_ids.get(str(entry.get("lesson"))) if entry.get("lesson") else None
            # A course's kanji data is the shared row's, which is KanjiBase's:
            # a library deck never keeps its own.
            row.kunyomi = row.onyomi = row.meanings = None
            by_char[entry["char"]] = row
        # Kanji the course no longer teaches. Their words go with them (the
        # foreign key cascades), which is right: KanjiBase removed them from
        # this course. A SQL DELETE rather than ``session.delete``, which would
        # lazy-load each row's words first — not allowed on an async session.
        await self._session.flush()
        if existing:
            await self._session.execute(
                delete(models.DeckKanji).where(
                    models.DeckKanji.id.in_([row.id for row in existing.values()])
                )
            )
        return by_char

    async def _sync_words(
        self,
        deck: models.Deck,
        kanji: list[dict[str, Any]],
        entries: dict[str, models.DeckKanji],
        primary_language: str,
        result: CourseResult,
    ) -> None:
        entry_ids = [row.id for row in entries.values()]
        existing = {
            row.id: row
            for row in await self._session.scalars(
                select(models.VocabItem)
                .join(models.DeckKanji, models.VocabItem.deck_kanji_id == models.DeckKanji.id)
                .where(models.DeckKanji.deck_id == deck.id)
            )
        } if entry_ids else {}

        seen: set[uuid.UUID] = set()
        for entry in kanji:
            entry_row = entries[entry["char"]]
            for position, word in enumerate(entry.get("words", [])):
                row_id = word_row_id(deck.id, word["id"])
                if row_id in seen:
                    continue  # listed twice under one kanji: KanjiBase's checks flag it
                seen.add(row_id)
                try:
                    segments = parse_tango(word["tango"])
                except ValueError as exc:
                    result.notes.append(f"{word['tango']}: {exc}")
                    continue
                meanings = {key: value for key, value in dict(word.get("meaning", {})).items() if value}
                fields = {
                    "deck_kanji_id": entry_row.id,
                    "position": position,
                    "tango_raw": word["tango"],
                    "surface": surface_of(segments),
                    "reading": reading_of(segments),
                    "segments": [segment.model_dump() for segment in segments],
                    "imi": meanings.get(primary_language, ""),
                    "meanings": meanings,
                    # One list of tags in the app: KanjiBase's grammar labels,
                    # then its source and free tags (genki:L03, jlpt:N5, …).
                    "labels": list(dict.fromkeys([*word.get("labels", []), *word.get("tags", [])])),
                    "level": int(word.get("level", 0)),
                    "notes": dict(word.get("notes", {})),
                    "examples": list(word.get("examples", [])),
                    "kb_entity_id": word["id"],
                }
                row = existing.get(row_id)
                if row is None:
                    self._session.add(models.VocabItem(id=row_id, **fields))
                    result.words_added += 1
                    continue
                changed = False
                for name, value in fields.items():
                    if getattr(row, name) != value:
                        setattr(row, name, value)
                        changed = True
                result.words_updated += int(changed)

        gone = [row_id for row_id in existing if row_id not in seen]
        if gone:
            await self._session.execute(delete(models.VocabItem).where(models.VocabItem.id.in_(gone)))
            result.words_removed = len(gone)
