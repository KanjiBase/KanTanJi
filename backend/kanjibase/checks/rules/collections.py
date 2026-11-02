"""Collections (shown as "orderings") and their lessons (shown as "sections")."""

from __future__ import annotations

from collections import defaultdict

from kanjibase.checks.engine import CheckContext, Rule, Severity, rule
from kanjibase.domain.documents import EntityType
from kanjibase.domain.slugs import DOWNLOAD_FORMATS


@rule(
    "collection.unknown_kanji",
    title="Section lists an undefined kanji",
    description="A section references a kanji that has no entry, so it is silently missing from the generated "
    "material.",
    severity=Severity.error,
    category="Structure",
)
def unknown_kanji(r: Rule, ctx: CheckContext):
    for item in ctx.state.collections:
        for lesson in item.data.get("lessons", []):
            missing = [c for c in lesson.get("kanji", []) if c not in ctx.state.kanji_by_char]
            if missing:
                yield ctx.finding(
                    r,
                    EntityType.collection,
                    item.id,
                    f"Section \"{lesson['name']}\" lists undefined kanji: {', '.join(missing)}.",
                    field="lessons",
                )


@rule(
    "collection.repeated_kanji",
    title="Kanji taught twice",
    description="A kanji appears in more than one section of the same ordering (or twice in one section).",
    severity=Severity.warning,
    category="Structure",
)
def repeated_kanji(r: Rule, ctx: CheckContext):
    for item in ctx.state.collections:
        seen: dict[str, list[str]] = defaultdict(list)
        for lesson in item.data.get("lessons", []):
            for char in lesson.get("kanji", []):
                seen[char].append(lesson["name"])
        for char, lessons in seen.items():
            if len(lessons) > 1:
                yield ctx.finding(
                    r,
                    EntityType.collection,
                    item.id,
                    f"{char} appears in {', '.join(lessons)}.",
                    field="lessons",
                )


@rule(
    "collection.duplicate_order",
    title="Sections share an order number",
    description="Two sections have the same order (junban), so their sequence is undefined.",
    severity=Severity.warning,
    category="Structure",
)
def duplicate_order(r: Rule, ctx: CheckContext):
    for item in ctx.state.collections:
        by_order: dict[int, list[str]] = defaultdict(list)
        for lesson in item.data.get("lessons", []):
            by_order[lesson.get("order", 0)].append(lesson["name"])
        for order, names in by_order.items():
            if len(names) > 1:
                yield ctx.finding(
                    r, EntityType.collection, item.id, f"Order {order} is used by {', '.join(names)}.", field="lessons"
                )


@rule(
    "collection.duplicate_key",
    title="Sections share a key",
    description="Two sections of an ordering have the same key. Only the first one gets downloads.",
    severity=Severity.error,
    category="Structure",
)
def duplicate_key(r: Rule, ctx: CheckContext):
    for item in ctx.state.collections:
        by_key: dict[str, list[str]] = defaultdict(list)
        for lesson in item.data.get("lessons", []):
            by_key[lesson["key"]].append(lesson["name"])
        for key, names in by_key.items():
            if len(names) > 1:
                yield ctx.finding(
                    r, EntityType.collection, item.id, f"Key {key} is used by {', '.join(names)}.", field="lessons"
                )


@rule(
    "collection.duplicate_slug",
    title="Orderings share a link name",
    description="Two orderings have the same slug. The second gets a numbered link instead of the one it asks for.",
    severity=Severity.error,
    category="Structure",
)
def duplicate_slug(r: Rule, ctx: CheckContext):
    by_slug: dict[str, list[str]] = defaultdict(list)
    for item in ctx.state.collections:
        if item.data.get("slug"):
            by_slug[item.data["slug"]].append(item.id)
    for slug, ids in by_slug.items():
        if len(ids) > 1:
            for item_id in ids:
                yield ctx.finding(r, EntityType.collection, item_id, f"Slug {slug} is used by {len(ids)} orderings.", field="slug")


@rule(
    "collection.section_slug",
    title="Section link name cannot be used",
    description="A section's slug is used twice in the ordering, or is a download format name "
    f"({', '.join(DOWNLOAD_FORMATS)}). It gets a numbered link instead.",
    severity=Severity.error,
    category="Structure",
)
def section_slug(r: Rule, ctx: CheckContext):
    for item in ctx.state.collections:
        seen: set[str] = set()
        for lesson in item.data.get("lessons", []):
            slug = lesson.get("slug")
            if not slug:
                continue
            if slug in DOWNLOAD_FORMATS:
                yield ctx.finding(r, EntityType.collection, item.id, f"Section \"{lesson['name']}\": {slug} is reserved.", field="lessons")
            elif slug in seen:
                yield ctx.finding(r, EntityType.collection, item.id, f"Section \"{lesson['name']}\": {slug} is used twice.", field="lessons")
            seen.add(slug)
