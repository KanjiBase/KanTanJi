"""Collections (shown as "orderings") and their lessons (shown as "sections")."""

from __future__ import annotations

import copy
from collections import defaultdict

from kanjibase.checks.engine import CheckContext, Fix, Rule, Severity, rule
from kanjibase.domain.documents import EntityType
from kanjibase.domain.slugs import DOWNLOAD_FORMATS, SLUG_MAX_LENGTH, collection_slugs, section_slugs, unique_lessons


def _study_order(data: dict) -> list[dict]:
    """Lessons of a copied document in the order they are taught (see ``unique_lessons``)."""
    return sorted(data.get("lessons", []), key=lambda lesson: (lesson.get("order", 0), lesson["key"]))


def _keep_first(data: dict, char: str) -> dict:
    """The document with ``char`` only where it is first taught."""
    fixed = copy.deepcopy(data)
    seen = False
    for lesson in _study_order(fixed):
        kept = []
        for kanji in lesson.get("kanji", []):
            if kanji != char or not seen:
                kept.append(kanji)
            seen = seen or kanji == char
        lesson["kanji"] = kept
    return fixed


def _renumbered(data: dict) -> dict:
    """Push tied sections down just far enough; numbers that are fine stay."""
    fixed = copy.deepcopy(data)
    previous = None
    for lesson in _study_order(fixed):
        order = lesson.get("order", 0)
        lesson["order"] = order if previous is None else max(order, previous + 1)
        previous = lesson["order"]
    return fixed


def _rekeyed(data: dict) -> dict:
    """Give every section but the first of each key a new one, so it gets downloads."""
    fixed = copy.deepcopy(data)
    taken = {lesson["key"] for lesson in fixed.get("lessons", [])}
    first = {id(lesson) for lesson in unique_lessons(fixed.get("lessons", []))}
    for lesson in _study_order(fixed):
        if id(lesson) in first:
            continue
        key, suffix = f"{lesson['key']}-2", 3
        while key in taken:
            key, suffix = f"{lesson['key']}-{suffix}", suffix + 1
        taken.add(key)
        lesson["key"] = key
    return fixed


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
        keys: dict[str, set[str]] = defaultdict(set)
        for lesson in item.data.get("lessons", []):
            for char in lesson.get("kanji", []):
                seen[char].append(lesson["name"])
                keys[char].add(lesson["key"])
        for char, lessons in seen.items():
            if len(lessons) > 1:
                # Twice in one section is a slip; across sections it may be a deliberate review.
                yield ctx.finding(
                    r,
                    EntityType.collection,
                    item.id,
                    f"{char} appears in {', '.join(lessons)}.",
                    field="lessons",
                    fix=Fix(
                        f"Keep {char} only where it is first taught",
                        EntityType.collection,
                        item.id,
                        _keep_first(item.data, char),
                        safe=len(keys[char]) == 1,
                    ),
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
                    r,
                    EntityType.collection,
                    item.id,
                    f"Order {order} is used by {', '.join(names)}.",
                    field="lessons",
                    fix=Fix("Renumber sections, keeping their sequence", EntityType.collection, item.id, _renumbered(item.data)),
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
                    r,
                    EntityType.collection,
                    item.id,
                    f"Key {key} is used by {', '.join(names)}.",
                    field="lessons",
                    fix=Fix("Give the later section its own key", EntityType.collection, item.id, _rekeyed(item.data)),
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
    resolved = collection_slugs((item.id, item.data) for item in ctx.state.collections)
    for slug, ids in by_slug.items():
        if len(ids) > 1:
            for item_id in ids:
                # Storing the link it already has settles the clash without moving any URL.
                actual = resolved[item_id].slug
                fix = None
                if actual != slug and len(actual) <= SLUG_MAX_LENGTH:
                    data = {**ctx.state.get(item_id).data, "slug": actual}
                    fix = Fix(f"Keep its current link {actual}", EntityType.collection, item_id, data)
                yield ctx.finding(r, EntityType.collection, item_id, f"Slug {slug} is used by {len(ids)} orderings.", field="slug", fix=fix)


@rule(
    "collection.section_slug",
    title="Section link name cannot be used",
    description="A section's slug is used twice in the ordering, or is a download format name "
    f"({', '.join(DOWNLOAD_FORMATS)}). It gets a numbered link instead.",
    severity=Severity.error,
    category="Structure",
)
def section_slug(r: Rule, ctx: CheckContext):
    def fix(item, lesson: dict, slug: str) -> Fix | None:
        # As with orderings: store the numbered link the section already has.
        actual = section_slugs(item.data.get("lessons", [])).get(lesson["key"], slug)
        if actual == slug or len(actual) > SLUG_MAX_LENGTH:
            return None
        fixed = copy.deepcopy(item.data)
        for other in fixed["lessons"]:
            if other["key"] == lesson["key"] and other.get("slug") == slug:
                other["slug"] = actual
        return Fix(f"Keep its current link {actual}", EntityType.collection, item.id, fixed)

    for item in ctx.state.collections:
        seen: set[str] = set()
        for lesson in item.data.get("lessons", []):
            slug = lesson.get("slug")
            if not slug:
                continue
            if slug in DOWNLOAD_FORMATS:
                yield ctx.finding(
                    r,
                    EntityType.collection,
                    item.id,
                    f"Section \"{lesson['name']}\": {slug} is reserved.",
                    field="lessons",
                    fix=fix(item, lesson, slug),
                )
            elif slug in seen:
                yield ctx.finding(
                    r,
                    EntityType.collection,
                    item.id,
                    f"Section \"{lesson['name']}\": {slug} is used twice.",
                    field="lessons",
                    fix=fix(item, lesson, slug),
                )
            seen.add(slug)
