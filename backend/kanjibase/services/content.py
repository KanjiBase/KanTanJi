"""Reading content and committing revisions.

:meth:`ContentService.commit` is the single write path into the head tables;
it is only called when a proposal is merged (or by the initial bootstrap).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from kanjibase.core.errors import Conflict, InvalidData, NotFound
from kanjibase.db.models import ChangeOp, Revision, User
from kanjibase.domain.documents import (
    EntityType,
    entity_key,
    entity_parent,
    legacy_anki_guid,
    validate_document,
    word_home,
)
from kanjibase.external.reference import ReferenceData
from kanjibase.repositories import ContentRepository, Head


@dataclass(frozen=True)
class PlannedChange:
    entity_id: str
    entity_type: EntityType
    op: ChangeOp
    data: dict[str, Any] | None
    #: Translations: (entry id, language) it is the text of.
    target: tuple[str, str] | None = None


def validated(
    entity_type: EntityType, data: dict[str, Any] | None, base: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Validate a proposed document; ``base`` is the stored version it replaces."""
    if data is None:
        raise InvalidData("A document is required.")
    try:
        doc = validate_document(entity_type, data)
    except ValidationError as exc:
        raise InvalidData(
            f"Invalid {entity_type.value}.",
            details=[{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors(include_url=False)],
        ) from exc
    if entity_type is EntityType.vocab and not doc.get("anki_guid"):
        # An existing word keeps the note its learners already study, even when
        # it has meanwhile moved to another kanji or had its furigana edited.
        source = base or doc
        doc["anki_guid"] = source.get("anki_guid") or legacy_anki_guid(source.get("kanji"), source["tango"])
    return doc


def moved_home(entity_type: EntityType, base: dict[str, Any] | None, data: dict[str, Any] | None) -> str | None:
    """Kanji a word update moves the word to; ``None`` when it stays (or loses its anchor)."""
    if entity_type is not EntityType.vocab or base is None or data is None:
        return None
    home = word_home(data)
    return home if home and home != word_home(base) else None


class ContentService:
    def __init__(self, content: ContentRepository, reference: ReferenceData) -> None:
        self.content = content
        self.reference = reference

    # -- writes ----------------------------------------------------------
    async def commit(
        self,
        changes: Sequence[PlannedChange],
        *,
        message: str,
        author: User | None,
        proposer: str = "",
        proposal_id: int | None = None,
    ) -> Revision:
        if not changes:
            raise InvalidData("Nothing to commit.")
        existing = await self.content.get_many(c.entity_id for c in changes)
        await self._check_unique_kanji(changes, existing)
        placed = await self._place_moved_words(changes, existing)

        revision = await self.content.add_revision(
            Revision(
                message=message,
                author_id=author.id if author else None,
                proposer=proposer,
                proposal_id=proposal_id,
                change_count=len(changes),
            )
        )
        for change in changes:
            entity = existing.get(change.entity_id)
            if change.entity_type is EntityType.translation:
                if change.target is None:
                    raise InvalidData("A translation needs the entry and language it belongs to.")
                await self.content.write_translation(
                    revision_id=revision.id,
                    entity_id=change.entity_id,
                    op=change.op,
                    data=None if change.op is ChangeOp.delete else validated(change.entity_type, change.data),
                    target_id=change.target[0],
                    lang=change.target[1],
                )
                continue
            if change.op is ChangeOp.delete:
                if not await self.content.delete(revision_id=revision.id, entity_id=change.entity_id):
                    raise Conflict(f"{change.entity_type.value} {change.entity_id} no longer exists.")
                existing.pop(change.entity_id, None)
                continue

            data = validated(change.entity_type, change.data, entity.data if entity else None)
            if change.entity_id in placed:
                data["position"] = placed[change.entity_id]
            if change.op is ChangeOp.create:
                if entity is not None:
                    raise Conflict(f"{change.entity_type.value} {change.entity_id} already exists.")
            elif entity is None:
                raise Conflict(f"{change.entity_type.value} {change.entity_id} no longer exists.")
            await self.content.write(
                revision_id=revision.id,
                entity_id=change.entity_id,
                entity_type=change.entity_type,
                op=change.op,
                data=data,
                key=entity_key(change.entity_type, data),
                parent=entity_parent(change.entity_type, data),
            )
            # A later change in the same set sees this one (an entry is changed once per proposal).
            existing[change.entity_id] = Head(
                change.entity_id, change.entity_type.value, "", None, data, revision.id, revision.id
            )
        await self.content.session.flush()
        return revision

    async def _check_unique_kanji(self, changes: Sequence[PlannedChange], existing: dict[str, Head]) -> None:
        """A character may have one entry only — the one invariant enforced on write."""
        writes = [
            c for c in changes if c.entity_type is EntityType.kanji and c.op is not ChangeOp.delete and c.data
        ]
        if not writes:
            return
        deleted = {c.entity_id for c in changes if c.op is ChangeOp.delete}
        current = await self.content.kanji_ids(c.data["char"] for c in writes)  # type: ignore[index]
        claimed: dict[str, str] = {}
        for change in writes:
            char = change.data["char"]  # type: ignore[index]
            if claimed.setdefault(char, change.entity_id) != change.entity_id:
                raise Conflict(f"Kanji {char} is created twice in one change set.")
            owner = current.get(char)
            if owner and owner != change.entity_id and owner not in deleted:
                raise Conflict(f"Kanji {char} already exists.")

    async def missing_kanji(self, chars: set[str], changes: Sequence[PlannedChange]) -> set[str]:
        """Which of ``chars`` have no kanji entry once ``changes`` are applied."""
        if not chars:
            return set()
        written = {
            c.data["char"]
            for c in changes
            if c.entity_type is EntityType.kanji and c.op is not ChangeOp.delete and c.data
        }
        # A kanji deleted, or renamed to another character, no longer holds its old one.
        leaving = {
            c.entity_id
            for c in changes
            if c.entity_type is EntityType.kanji and (c.op is ChangeOp.delete or c.data and c.data["char"] not in chars)
        }
        current = await self.content.kanji_ids(chars)
        present = {char for char, entity_id in current.items() if entity_id not in leaving}
        return chars - present - written

    async def _place_moved_words(self, changes: Sequence[PlannedChange], existing: dict[str, Head]) -> dict[str, int]:
        """Words moved to another kanji: that kanji must exist, and they go to the end of its list.

        A position only orders the words of one kanji, so the one a moved word
        brings along means nothing at its new home. A position set along with
        the move (a sheet import places its words itself) is kept. Returns
        entity id -> position.
        """
        moves: dict[str, str] = {}
        for change in changes:
            entity = existing.get(change.entity_id)
            if change.op is ChangeOp.update and entity is not None:
                home = moved_home(change.entity_type, entity.data, change.data)
                if home:
                    moves[change.entity_id] = home
        if not moves:
            return {}
        missing = await self.missing_kanji(set(moves.values()), changes)
        if missing:
            raise Conflict(f"Kanji {', '.join(sorted(missing))} is not in the database, so no word can move to it.")

        written = {c.entity_id: c for c in changes}
        kept = {
            entity_id
            for entity_id in moves
            if written[entity_id].data.get("position", 0) != existing[entity_id].data.get("position", 0)  # type: ignore[union-attr]
        }
        placed: dict[str, int] = {}
        for home in sorted(set(moves.values())):
            # Words already there keep their places, including ones this change set edits.
            positions = [w.data.get("position", 0) for w in await self.content.vocab_of(home) if w.id not in written]
            positions += [
                c.data.get("position", 0)
                for c in changes
                if c.entity_type is EntityType.vocab
                and c.op is not ChangeOp.delete
                and c.data
                and (c.entity_id not in moves or c.entity_id in kept)
                and word_home(c.data) == home
            ]
            position = max(positions, default=-1) + 1
            for entity_id, target in moves.items():
                if target == home and entity_id not in kept:
                    placed[entity_id] = position
                    position += 1
        return placed

    # -- reads -----------------------------------------------------------
    async def kanji_detail(self, char: str) -> dict[str, Any]:
        entity = await self.content.kanji_by_char(char)
        if entity is None:
            raise NotFound(f"Kanji {char} not found.")
        words = await self.content.vocab_of(char)
        return {
            "kanji": entity_out(entity),
            "vocab": [entity_out(w) for w in words],
            "reference": self.reference_for(char, entity.data.get("radical")),
        }

    def reference_for(self, char: str, radical_override: int | None = None) -> dict[str, Any]:
        entry = self.reference.kanjidic.get(char)
        return {
            "kanjidic": entry,
            "radical": self.reference.radical_of(char, radical_override),
            "radical_source": "manual" if radical_override else ("kanjidic" if entry else None),
        }

    async def get_entity(self, entity_id: str) -> Head:
        entity = await self.content.get(entity_id)
        if entity is None:
            raise NotFound("Entry not found.")
        return entity


def entity_out(entity: Head) -> dict[str, Any]:
    return {
        "id": entity.id,
        "type": entity.type,
        "key": entity.key,
        "data": entity.data,
        "revision_id": entity.revision_id,
        "created_revision_id": entity.created_revision_id,
    }
