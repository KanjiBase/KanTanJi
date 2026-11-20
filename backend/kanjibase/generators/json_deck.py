"""JSON exports.

* ``deck`` — exactly the shape the mobile app imports from ``data/decks/*.json``
  (``backend/app/services/deck_io.py``): ``[{kanji, kunyomi, onyomi, vocab: [{tango, imi}]}]``.
  Once the mobile backend reads from here, it no longer needs JSON files at all.
* ``lively`` — the same shape the old generator produced for LivelyKanji.
"""

from __future__ import annotations

import json
from typing import Any

from kanjibase.domain.documents import reading_texts
from kanjibase.generators.material import Material


def deck_document(material: Material) -> list[dict[str, Any]]:
    out = []
    for entry in material.kanji:
        out.append(
            {
                "kanji": entry.char,
                "kunyomi": ", ".join(reading_texts(entry.data, "kunyomi")),
                "onyomi": ", ".join(reading_texts(entry.data, "onyomi")),
                "vocab": [{"tango": w.data["tango"], "imi": material.meaning(w.data)} for w in entry.words],
            }
        )
    return out


def app_library_document(material: Material, collection: Any, *, release: str | None, revision_id: int) -> dict[str, Any]:
    """A whole course for the KanTanJi app's library, with stable ids.

    Unlike ``deck_document`` it keeps every entity's id, every language's
    meaning, the lessons, and each word's importance level. The app needs the
    ids above all: it keys its own rows on them, so a content edit updates a
    word in place instead of replacing it — which would silently drop it from
    every learner's custom deck and invalidate practice they did offline.

    ``material`` must be built for the whole collection (no lesson filter) with
    ``max_significance`` at its maximum, so the app can do its own filtering.
    """
    lessons = sorted(collection.data.get("lessons", []), key=lambda lesson: lesson.get("order", 0))
    visible = [lesson for lesson in lessons if not lesson.get("hidden")]
    first_lesson: dict[str, str] = {}
    for lesson in visible:
        for char in lesson.get("kanji", []):
            first_lesson.setdefault(char, lesson["key"])

    kanji = []
    for entry in material.kanji:
        lesson_key = first_lesson.get(entry.char)
        if lesson_key is None:
            continue  # only in a hidden lesson
        kanji.append(
            {
                "id": entry.item.id,
                "char": entry.char,
                "meaning": dict(entry.data.get("meaning", {})),
                "onyomi": reading_texts(entry.data, "onyomi"),
                "kunyomi": reading_texts(entry.data, "kunyomi"),
                # Source tags (jlpt:N5, wk:3) and free tags; see domain.tagging.
                "tags": list(entry.data.get("tags", [])),
                "lesson": lesson_key,
                "words": [
                    {
                        "id": word.item.id,
                        "tango": word.data["tango"],
                        "meaning": dict(word.data.get("meaning", {})),
                        "labels": list(word.data.get("labels", [])),
                        "tags": list(word.data.get("tags", [])),
                        "level": word.significance,
                    }
                    for word in entry.words
                ],
            }
        )
    return {
        "release": release,
        "revision_id": revision_id,
        "collection": {
            "id": collection.id,
            "name": collection.data["name"],
            "description": collection.data.get("description", ""),
        },
        "lessons": [
            {"key": lesson["key"], "name": lesson["name"], "order": lesson.get("order", 0), "kanji": list(lesson.get("kanji", []))}
            for lesson in visible
        ],
        "kanji": kanji,
    }


def render(material: Material) -> bytes:
    return json.dumps(deck_document(material), ensure_ascii=False, indent=1).encode("utf-8")
