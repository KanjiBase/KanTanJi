"""URL names of orderings and sections.

An explicit ``slug`` on the document wins. Without one the slug follows the
name, so existing data has links from the start; ``kanjibase backfill-slugs``
stores these same values so that later renames leave the links alone.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

#: Last path segment of a published file. A section cannot be called any of
#: these, or ``/{ordering}/{x}`` would be ambiguous.
DOWNLOAD_FORMATS = ("anki", "anki-advanced", "pdf", "html", "json", "lively")
SLUG_PATTERN = r"^[a-z0-9][a-z0-9_-]*$"
SLUG_MAX_LENGTH = 80


def slugify(text: str) -> str:
    """``Písmo I - Lekce 1`` -> ``pismo-i-lekce-1``; empty if nothing Latin remains."""
    ascii_only = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_only.lower()).strip("-")[:SLUG_MAX_LENGTH].rstrip("-")


def _claim(base: str, taken: set[str], reserved: Iterable[str] = ()) -> str:
    slug, suffix = base, 2
    while slug in taken or slug in reserved:
        slug, suffix = f"{base}-{suffix}", suffix + 1
    taken.add(slug)
    return slug


def unique_lessons(lessons: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Lessons in study order, keeping the first of any that share a key."""
    seen: dict[str, dict[str, Any]] = {}
    for lesson in sorted(lessons, key=lambda lesson: (lesson.get("order", 0), lesson["key"])):
        seen.setdefault(lesson["key"], lesson)
    return list(seen.values())


def section_slugs(lessons: Iterable[dict[str, Any]]) -> dict[str, str]:
    """Slug per lesson key. Hidden lessons take part, so showing one moves no link."""
    ordered = unique_lessons(lessons)
    taken: set[str] = set()
    out: dict[str, str] = {}
    # Explicit slugs first: a generated one must never push an editor's aside.
    for lesson in ordered:
        if lesson.get("slug"):
            out[lesson["key"]] = _claim(lesson["slug"], taken, DOWNLOAD_FORMATS)
    for number, lesson in enumerate(ordered, start=1):
        if lesson["key"] not in out:
            out[lesson["key"]] = _claim(slugify(lesson["name"]) or f"section-{number}", taken, DOWNLOAD_FORMATS)
    return out


@dataclass
class CollectionSlugs:
    slug: str
    sections: dict[str, str] = field(default_factory=dict)


def collection_slugs(collections: Iterable[tuple[str, dict[str, Any]]]) -> dict[str, CollectionSlugs]:
    """Slugs per collection id, for every ``(id, document)``.

    Ordered by id, which never changes, so adding an ordering cannot rename an
    existing one's link.
    """
    ordered = sorted(collections, key=lambda pair: pair[0])
    taken: set[str] = set()
    out: dict[str, str] = {}
    for collection_id, data in ordered:
        if data.get("slug"):
            out[collection_id] = _claim(data["slug"], taken)
    for number, (collection_id, data) in enumerate(ordered, start=1):
        if collection_id not in out:
            out[collection_id] = _claim(slugify(data["name"]) or f"ordering-{number}", taken)
    return {i: CollectionSlugs(out[i], section_slugs(data.get("lessons", []))) for i, data in ordered}
