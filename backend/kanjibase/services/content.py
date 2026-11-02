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
from kanjibase.db.models import ChangeOp, Entity, EntityVersion, Revision, User
from kanjibase.domain.documents import (
    EntityType,
    entity_key,
    entity_parent,
    legacy_anki_guid,
    validate_document,
)
from kanjibase.external.reference import ReferenceData
from kanjibase.repositories import ContentRepository


@dataclass(frozen=True)
class PlannedChange:
    entity_id: str
    entity_type: EntityType
    op: ChangeOp
    data: dict[str, Any] | None


def validated(entity_type: EntityType, data: dict[str, Any] | None) -> dict[str, Any]:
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
        doc["anki_guid"] = legacy_anki_guid(doc.get("kanji"), doc["tango"])
    return doc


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
            if change.op is ChangeOp.delete:
                if entity is None:
                    raise Conflict(f"{change.entity_type.value} {change.entity_id} no longer exists.")
                await self.content.remove(entity)
                await self.content.add_version(
                    EntityVersion(
                        revision_id=revision.id,
                        entity_id=entity.id,
                        entity_type=entity.type,
                        key=entity.key,
                        op=ChangeOp.delete,
                        data=None,
                    )
                )
                continue

            data = validated(change.entity_type, change.data)
            key = entity_key(change.entity_type, data)
            if change.op is ChangeOp.create:
                if entity is not None:
                    raise Conflict(f"{change.entity_type.value} {change.entity_id} already exists.")
                entity = Entity(
                    id=change.entity_id,
                    type=change.entity_type.value,
                    created_revision_id=revision.id,
                )
                existing[entity.id] = entity
            elif entity is None:
                raise Conflict(f"{change.entity_type.value} {change.entity_id} no longer exists.")
            entity.key = key
            entity.parent = entity_parent(change.entity_type, data)
            entity.data = data
            entity.revision_id = revision.id
            await self.content.put(entity)
            await self.content.add_version(
                EntityVersion(
                    revision_id=revision.id,
                    entity_id=entity.id,
                    entity_type=change.entity_type.value,
                    key=key,
                    op=change.op,
                    data=data,
                )
            )
        await self.content.session.flush()
        return revision

    async def _check_unique_kanji(self, changes: Sequence[PlannedChange], existing: dict[str, Entity]) -> None:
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

    async def get_entity(self, entity_id: str) -> Entity:
        entity = await self.content.get(entity_id)
        if entity is None:
            raise NotFound("Entry not found.")
        return entity


def entity_out(entity: Entity) -> dict[str, Any]:
    return {
        "id": entity.id,
        "type": entity.type,
        "key": entity.key,
        "data": entity.data,
        "revision_id": entity.revision_id,
        "created_revision_id": entity.created_revision_id,
    }
