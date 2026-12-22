"""JSON exports.

* ``deck`` — exactly the shape the mobile app imports from ``data/decks/*.json``
  (``backend/app/services/deck_io.py``): ``[{kanji, kunyomi, onyomi, vocab: [{tango, imi}]}]``.
  Once the mobile backend reads from here, it no longer needs JSON files at all.
* ``lively`` — the same shape the old generator produced for LivelyKanji.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from kanjibase.domain.coverage import coverage_percent
from kanjibase.domain.documents import reading_texts
from kanjibase.domain.state import ContentState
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


def _per_language(states: dict[str, ContentState], entity_id: str, read: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    """What ``read`` finds in the entity's document in each language, where it finds anything."""
    found = {}
    for language, state in states.items():
        item = state.get(entity_id)
        value = read(item.data) if item is not None else None
        if value:
            found[language] = value
    return found


def _notes(states: dict[str, ContentState], entity_id: str) -> dict[str, list[dict[str, Any]]]:
    return _per_language(states, entity_id, lambda data: [dict(n) for n in data.get("notes") or [] if n.get("text")])


def _lesson_names(states: dict[str, ContentState], collection_id: str, index: int) -> dict[str, str]:
    return _per_language(states, collection_id, lambda data: data["lessons"][index].get("name"))


def _examples(states: dict[str, ContentState], word: Any) -> list[dict[str, Any]]:
    translated = _per_language(
        states, word.id, lambda data: [example.get("translation", "") for example in data.get("examples") or []]
    )
    return [
        {"text": example["text"], "translations": {lang: texts[i] for lang, texts in translated.items() if texts[i]}}
        for i, example in enumerate(word.data.get("examples") or [])
    ]


def app_library_document(
    material: Material,
    collection: Any,
    *,
    states: dict[str, ContentState],
    primary: str,
    release: str | None,
    revision_id: int,
) -> dict[str, Any]:
    """A whole course for the KanTanJi app's library, with stable ids.

    Unlike ``deck_document`` it keeps every entity's id, every language's
    meaning, the lessons, and each word's importance level. The app needs the
    ids above all: it keys its own rows on them, so a content edit updates a
    word in place instead of replacing it — which would silently drop it from
    every learner's custom deck and invalidate practice they did offline.

    ``material`` must be built for the whole collection (no lesson filter) with
    ``max_significance`` at its maximum, so the app can do its own filtering.

    ``states`` holds the same content composed in each configured language, in
    order; ``material`` and ``collection`` come from the ``primary`` one. A text
    missing in a language is left out, never borrowed. ``coverage`` lists every
    configured language, also those the course has nothing in yet.
    """
    # With each lesson's place in the collection, which is the same in every language.
    lessons = sorted(enumerate(collection.data.get("lessons", [])), key=lambda pair: pair[1].get("order", 0))
    visible = [lesson for _, lesson in lessons if not lesson.get("hidden")]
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
                "notes": _notes(states, entry.item.id),
                "lesson": lesson_key,
                "words": [
                    {
                        "id": word.item.id,
                        "tango": word.data["tango"],
                        "meaning": dict(word.data.get("meaning", {})),
                        "labels": list(word.data.get("labels", [])),
                        "tags": list(word.data.get("tags", [])),
                        "level": word.significance,
                        "notes": _notes(states, word.item.id),
                        "examples": _examples(states, word.item),
                    }
                    for word in entry.words
                ],
            }
        )
    return {
        "release": release,
        "revision_id": revision_id,
        "primary_language": primary,
        "coverage": [
            {"language": lang, "percent": coverage_percent(state, visible, lang)} for lang, state in states.items()
        ],
        "collection": {
            "id": collection.id,
            "name": collection.data["name"],
            "description": collection.data.get("description", ""),
            "names": _per_language(states, collection.id, lambda data: data.get("name")),
            "descriptions": _per_language(states, collection.id, lambda data: data.get("description")),
        },
        "lessons": [
            {
                "key": lesson["key"],
                "name": lesson["name"],
                "names": _lesson_names(states, collection.id, index),
                "order": lesson.get("order", 0),
                "kanji": list(lesson.get("kanji", [])),
            }
            for index, lesson in lessons
            if not lesson.get("hidden")
        ],
        "kanji": kanji,
    }


def render(material: Material) -> bytes:
    return json.dumps(deck_document(material), ensure_ascii=False, indent=1).encode("utf-8")
