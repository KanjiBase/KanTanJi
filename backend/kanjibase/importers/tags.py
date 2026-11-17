"""Attach the managed tags (Genki / JLPT / WaniKani) to stored entries.

Two entry points, both add-only (see :mod:`kanjibase.domain.tagging`):

* :func:`tag_changes` — run over an import's planned changes, so every kanji
  and word an import creates or updates leaves with its tags.
* :func:`plan_tag_backfill` — tag what is already in the database
  (``kanjibase backfill-tags``). Running it twice changes nothing.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from kanjibase.db.models import ChangeOp
from kanjibase.domain.documents import EntityType, entity_key, validate_document
from kanjibase.domain.state import ContentState
from kanjibase.domain.tagging import TagIndex, namespace_of
from kanjibase.services.proposals import ChangeInput

_TAGGED = (EntityType.kanji, EntityType.vocab)


def tag_changes(changes: list[ChangeInput], index: TagIndex | None) -> list[ChangeInput]:
    """The same changes, with missing managed tags added to created/updated entries."""
    if not index:
        return changes
    out = []
    for change in changes:
        if change.op is not ChangeOp.delete and change.entity_type in _TAGGED and change.data is not None:
            data, added = index.add_missing(change.entity_type.value, change.data)
            if added:
                change = ChangeInput(change.op, change.entity_type, change.entity_id, data)
        out.append(change)
    return out


@dataclass
class TagBackfillPlan:
    changes: list[ChangeInput] = field(default_factory=list)
    #: Tags added per namespace.
    added: Counter = field(default_factory=Counter)
    #: ``"key: tag"`` — managed tags the lists do not support; left as they are.
    stale: list[str] = field(default_factory=list)
    #: Entries per type that got at least one tag / that the lists know nothing about.
    tagged: Counter = field(default_factory=Counter)
    untagged: Counter = field(default_factory=Counter)

    def summary(self) -> str:
        lines = [f"entries to update: {len(self.changes)}"]
        lines += [f"{namespace} tags added: {count}" for namespace, count in sorted(self.added.items())]
        lines += [f"{kind} without any list tag: {count}" for kind, count in sorted(self.untagged.items())]
        lines.append(f"tags the lists do not support (kept): {len(self.stale)}")
        return "\n".join(lines)


def plan_tag_backfill(state: ContentState, index: TagIndex) -> TagBackfillPlan:
    plan = TagBackfillPlan()
    if not index:
        return plan
    for entity_type in _TAGGED:
        for item in state.of_type(entity_type):
            key = entity_key(entity_type, item.data)
            data, added = index.add_missing(entity_type.value, item.data)
            for tag in index.stale(entity_type.value, item.data):
                plan.stale.append(f"{entity_type.value} {key}: {tag}")
            if not index.expected(entity_type.value, item.data):
                plan.untagged[entity_type.value] += 1
            if not added:
                continue
            plan.tagged[entity_type.value] += 1
            plan.added.update(namespace_of(tag) or "other" for tag in added)
            plan.changes.append(ChangeInput(ChangeOp.update, entity_type, item.id, validate_document(entity_type, data)))
    return plan
