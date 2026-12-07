"""Language text of an entry, stored as translation entities.

Every kanji, word, collection and asset is stored as a language-free *base*
document (characters, readings, structure) plus one *translation* document per
language holding that entry's text in it: meaning, example translations, notes,
names. Each translation is an entity of its own, so it has its own history and
review, and edits in two languages never touch the same row.

The rest of KanjiBase — API, checks, generators, importers, proposals — works
on the *composed* document, the shape the content model in
:mod:`kanjibase.domain.documents` describes: :func:`join` builds it from the
stored parts and :func:`split` takes it apart again on write. In the composed
document ``meaning`` carries every language; the other texts are those of the
primary language.

Stored documents written before the split still hold their text themselves
(:func:`is_combined`); they are read as they are and split on their next write.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from kanjibase.domain.documents import (
    AssetDoc,
    CollectionDoc,
    EntityType,
    Example,
    KanjiDoc,
    Lesson,
    Note,
    VocabDoc,
)

#: ``entity.type`` of translation rows. Deliberately not an :class:`EntityType`:
#: translations are never listed, searched or proposed on their own.
TRANSLATION = "translation"

_NAMESPACE = uuid.UUID("6f1c7f3e-2b7a-4d38-9a51-0c2f5d8e4b19")

#: Text fields each type keeps in its translations, besides ``meaning``.
_TEXT_FIELDS: dict[EntityType, tuple[str, ...]] = {
    EntityType.kanji: ("meaning", "notes"),
    EntityType.vocab: ("meaning", "notes", "examples"),
    EntityType.collection: ("name", "description", "lessons"),
    EntityType.asset: ("title", "description", "attribution"),
}

#: Top-level keys that only a composed (or not yet split) document has.
_COMBINED_MARKERS: dict[EntityType, str] = {
    EntityType.kanji: "meaning",
    EntityType.vocab: "meaning",
    EntityType.collection: "name",
    EntityType.asset: "title",
}

_MODELS = {
    EntityType.kanji: KanjiDoc,
    EntityType.vocab: VocabDoc,
    EntityType.collection: CollectionDoc,
    EntityType.asset: AssetDoc,
}


class NoteText(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = ""
    text: str = ""


class ExampleText(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: The Japanese sentence it translates.
    text: str
    translation: str


class LessonText(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    name: str


class TranslationDoc(BaseModel):
    """One entry's text in one language."""

    model_config = ConfigDict(extra="forbid")

    target_type: EntityType
    target_id: str
    lang: str
    #: Kanji and words.
    meaning: str = ""
    #: Kanji and words: by position, as the entry lists its notes.
    notes: list[NoteText] = Field(default_factory=list)
    #: Words: each example sentence with its translation. Matched to the
    #: entry's examples by sentence, so reordering keeps them together.
    examples: list[ExampleText] = Field(default_factory=list)
    #: Collections and assets.
    description: str = ""
    #: Collections.
    name: str = ""
    #: Collections: lesson names, matched to the lessons by key.
    lessons: list[LessonText] = Field(default_factory=list)
    #: Assets.
    title: str = ""
    attribution: str = ""


def translation_id(target_id: str, lang: str) -> str:
    """Entity id of ``target_id``'s translation into ``lang``: one per pair, by construction."""
    return str(uuid.uuid5(_NAMESPACE, f"{target_id}:{lang}"))


def is_translation_id(value: str) -> bool:
    """Is ``value`` in the id space of translations (name-based UUIDs)?

    No entry may be created with such an id: it could take the place of a
    translation that does not exist yet.
    """
    try:
        return uuid.UUID(value).version == 5
    except ValueError:
        return False


def unknown_languages(entity_type: EntityType, composed: dict[str, Any], languages: list[str]) -> list[str]:
    """Languages a composed document has text in that are not configured."""
    if entity_type not in (EntityType.kanji, EntityType.vocab):
        return []
    return sorted(set(composed.get("meaning") or {}) - set(languages))


def translation_key(target_id: str, lang: str) -> str:
    return f"{target_id}:{lang}"


def is_translatable(entity_type: EntityType | str) -> bool:
    return entity_type in _TEXT_FIELDS or entity_type in {t.value for t in _TEXT_FIELDS}


def is_combined(entity_type: EntityType | str, data: dict[str, Any]) -> bool:
    """Does this stored document still hold its own text (written before the split)?"""
    return _COMBINED_MARKERS[EntityType(entity_type)] in data


def has_text(doc: dict[str, Any]) -> bool:
    """Does a translation document hold any text at all?"""
    for name in ("meaning", "description", "name", "title", "attribution"):
        if doc.get(name):
            return True
    if any(note.get("label") or note.get("text") for note in doc.get("notes", [])):
        return True
    return any(e.get("translation") for e in doc.get("examples", [])) or any(
        lesson.get("name") for lesson in doc.get("lessons", [])
    )


def language_order(langs: set[str] | list[str], configured: list[str]) -> list[str]:
    """Configured languages first, in their configured order, then any others."""
    present = set(langs)
    return [lang for lang in configured if lang in present] + sorted(present - set(configured))


# -- composed -> stored ---------------------------------------------------------
def split(
    entity_type: EntityType,
    composed: dict[str, Any],
    target_id: str,
    existing: dict[str, dict[str, Any]],
    primary: str,
) -> tuple[dict[str, Any], dict[str, dict[str, Any] | None]]:
    """Take a composed document apart: (base, lang -> translation or ``None`` to delete).

    ``existing`` holds the stored translations. The composed document carries
    every language's meaning but only the primary language's other texts, so
    the other languages keep theirs.
    """
    base = {k: v for k, v in composed.items() if k not in _TEXT_FIELDS[entity_type]}
    primary_text: dict[str, Any] = {}
    meanings: dict[str, str] = {}

    if entity_type in (EntityType.kanji, EntityType.vocab):
        meanings = {lang: text for lang, text in (composed.get("meaning") or {}).items() if text}
        notes = composed.get("notes") or []
        base["notes"] = [{k: v for k, v in n.items() if k not in ("label", "text")} for n in notes]
        primary_text["notes"] = [{"label": n.get("label", ""), "text": n.get("text", "")} for n in notes]
    if entity_type is EntityType.vocab:
        examples = composed.get("examples") or []
        base["examples"] = [{k: v for k, v in e.items() if k != "translation"} for e in examples]
        primary_text["examples"] = [
            {"text": e["text"], "translation": e["translation"]} for e in examples if e.get("translation")
        ]
    if entity_type is EntityType.collection:
        lessons = composed.get("lessons") or []
        base["lessons"] = [{k: v for k, v in lesson.items() if k != "name"} for lesson in lessons]
        primary_text["name"] = composed.get("name", "")
        primary_text["description"] = composed.get("description", "")
        primary_text["lessons"] = [
            {"key": lesson["key"], "name": lesson["name"]} for lesson in lessons if lesson.get("name")
        ]
    if entity_type is EntityType.asset:
        for name in ("title", "description", "attribution"):
            primary_text[name] = composed.get(name, "")

    translations: dict[str, dict[str, Any] | None] = {}
    for lang in {*existing, *meanings, primary}:
        doc = dict(existing.get(lang) or {"target_type": entity_type.value, "target_id": target_id, "lang": lang})
        if lang == primary:
            doc.update(primary_text)
        if entity_type in (EntityType.kanji, EntityType.vocab):
            doc["meaning"] = meanings.get(lang, "")
        doc = TranslationDoc.model_validate(doc).model_dump(mode="json")
        translations[lang] = doc if has_text(doc) else None
    return base, translations


# -- stored -> composed ---------------------------------------------------------
def join(
    entity_type: EntityType,
    base: dict[str, Any],
    translations: dict[str, dict[str, Any]],
    primary: str,
    languages: list[str],
) -> dict[str, Any]:
    """The composed document of a stored base and its translations."""
    if is_combined(entity_type, base):
        return base
    text = translations.get(primary) or {}
    composed = dict(base)

    if entity_type in (EntityType.kanji, EntityType.vocab):
        composed["meaning"] = {
            lang: translations[lang]["meaning"]
            for lang in language_order(list(translations), languages)
            if translations[lang].get("meaning")
        }
        note_text = text.get("notes") or []
        composed["notes"] = [
            _ordered(Note, {**(note_text[i] if i < len(note_text) else {"label": "", "text": ""}), **note})
            for i, note in enumerate(base.get("notes") or [])
        ]
    if entity_type is EntityType.vocab:
        translated = _Matcher(text.get("examples") or [], "text", "translation")
        composed["examples"] = [
            _ordered(Example, {**example, "translation": translated.take(example["text"])})
            for example in base.get("examples") or []
        ]
    if entity_type is EntityType.collection:
        names = _Matcher(text.get("lessons") or [], "key", "name")
        composed["name"] = text.get("name", "")
        composed["description"] = text.get("description", "")
        composed["lessons"] = [
            _ordered(Lesson, {**lesson, "name": names.take(lesson["key"])}) for lesson in base.get("lessons") or []
        ]
    if entity_type is EntityType.asset:
        for name in ("title", "description", "attribution"):
            composed[name] = text.get(name, "")
    return _ordered(_MODELS[entity_type], composed)


class _Matcher:
    """Hands out stored texts by what they belong to, each one once and in order:
    two lessons with the same key (or examples with the same sentence) keep
    their own texts."""

    def __init__(self, pairs: list[dict[str, str]], by: str, value: str) -> None:
        self._left: dict[str, list[str]] = {}
        for pair in pairs:
            self._left.setdefault(pair[by], []).append(pair[value])

    def take(self, owner: str) -> str:
        left = self._left.get(owner)
        return left.pop(0) if left else ""


def _ordered(model: type[BaseModel], data: dict[str, Any]) -> dict[str, Any]:
    """Keys in the model's field order, as validation writes them: stored and
    composed documents serialise identically."""
    out = {name: data[name] for name in model.model_fields if name in data}
    out.update({k: v for k, v in data.items() if k not in out})
    return out
