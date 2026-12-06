"""Source tags: Genki lesson, JLPT level, WaniKani level (see domain.tagging)."""

from __future__ import annotations

from kanjibase.checks.engine import CheckContext, Fix, Rule, Severity, rule
from kanjibase.domain.documents import EntityType

_TAGGED = (EntityType.kanji, EntityType.vocab)


@rule(
    "tags.missing",
    title="Source tags missing",
    description="The Genki, JLPT or WaniKani lists know this entry, but it lacks their tag. "
    "The fix only adds tags; `kanjibase backfill-tags` does it for everything at once.",
    severity=Severity.info,
    category="Tags",
)
def tags_missing(r: Rule, ctx: CheckContext):
    index = ctx.reference.tags
    if not index:
        return
    for entity_type in _TAGGED:
        for item in ctx.state.of_type(entity_type):
            data, added = index.add_missing(entity_type.value, item.data)
            if added:
                yield ctx.finding(
                    r,
                    entity_type,
                    item.id,
                    f"Missing tag(s): {', '.join(added)}.",
                    field="tags",
                    fix=Fix(f"Add {', '.join(added)}", entity_type, item.id, data),
                )


@rule(
    "tags.stale",
    title="Source tag not in the lists",
    description="A Genki / JLPT / WaniKani tag the installed lists do not give this entry — "
    "a typo, a reworded entry, or the list changed. Tags are never removed automatically.",
    severity=Severity.warning,
    category="Tags",
)
def tags_stale(r: Rule, ctx: CheckContext):
    index = ctx.reference.tags
    if not index:
        return
    for entity_type in _TAGGED:
        for item in ctx.state.of_type(entity_type):
            stale = index.stale(entity_type.value, item.data)
            if stale:
                kept = [t for t in item.data.get("tags", []) if t not in stale]
                yield ctx.finding(
                    r,
                    entity_type,
                    item.id,
                    f"Not supported by the lists: {', '.join(stale)}.",
                    field="tags",
                    fix=Fix(f"Remove {', '.join(stale)}", entity_type, item.id, {**item.data, "tags": kept}, safe=False),
                )
