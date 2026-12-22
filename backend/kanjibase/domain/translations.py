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

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from kanjibase.domain.documents import (
    AssetDoc,
    CollectionDoc,
    EntityType,
    Example,
    ExampleText,
    KanjiDoc,
    Lesson,
    LessonText,
    Note,
    NoteText,
    TranslationDoc,
    VocabDoc,
)

__all__ = ["ExampleText", "LessonText", "NoteText", "TranslationDoc"]

#: ``entity.type`` of translation rows. Translations are never listed,
#: searched or checked on their own; they are proposed and reviewed like any entry.
TRANSLATION = EntityType.translation.value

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

#: The text without which an entry does not exist in a language.
ESSENTIAL: dict[EntityType, str] = {
    EntityType.kanji: "meaning",
    EntityType.vocab: "meaning",
    EntityType.collection: "name",
    EntityType.asset: "title",
}

#: What a translation is written against: when one of these changes in the
#: entry, its translations may no longer fit.
_SOURCE_FIELDS: dict[EntityType, tuple[str, ...]] = {
    EntityType.kanji: ("char", "onyomi", "kunyomi", "notes"),
    EntityType.vocab: ("tango", "labels", "examples", "notes"),
    EntityType.collection: ("lessons",),
    EntityType.asset: ("file",),
}

_MODELS = {
    EntityType.kanji: KanjiDoc,
    EntityType.vocab: VocabDoc,
    EntityType.collection: CollectionDoc,
    EntityType.asset: AssetDoc,
}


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


def misplaced_text(doc: dict[str, Any]) -> list[str]:
    """Fields of a translation that hold text its entry's type has no place for."""
    allowed = set(_TEXT_FIELDS[EntityType(doc["target_type"])])
    defaults = TranslationDoc.model_fields
    return [
        name
        for name in ("meaning", "notes", "examples", "description", "name", "lessons", "title", "attribution")
        if name not in allowed and doc.get(name) not in (None, "", [], defaults[name].default)
    ]


def changed_languages(
    entity_type: EntityType, before: dict[str, Any], after: dict[str, Any], primary: str
) -> set[str] | None:
    """Languages whose text differs between two composed documents of one
    entry; ``None`` when the entry itself changed too (not only text)."""
    if not is_translatable(entity_type):
        return None
    before_base, before_text = split(entity_type, before, "entry", {}, primary)
    after_base, after_text = split(entity_type, after, "entry", {}, primary)
    if before_base != after_base:
        return None
    return {
        lang
        for lang in {*before_text, *after_text}
        if text_of(before_text.get(lang) or {}) != text_of(after_text.get(lang) or {})
    }


def text_of(doc: dict[str, Any]) -> dict[str, Any]:
    """A translation document without its bookkeeping: what a person wrote."""
    return {k: v for k, v in doc.items() if k != "source"}


def source_digest(entity_type: EntityType | str, base: dict[str, Any]) -> str:
    """Fingerprint of what an entry's translations are written against.

    ``base`` is the stored, language-free document (a not yet split one works
    too: only the fields in :data:`_SOURCE_FIELDS` count, minus their text).
    """
    entity_type = EntityType(entity_type)
    picked: dict[str, Any] = {}
    for name in _SOURCE_FIELDS[entity_type]:
        value = base.get(name)
        if name == "examples":
            value = [e.get("text") for e in value or []]
        elif name == "notes":
            value = len(value or [])
        elif name == "lessons":
            value = [lesson.get("key") for lesson in value or []]
        picked[name] = value
    raw = json.dumps(picked, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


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

    digest = source_digest(entity_type, base)
    translations: dict[str, dict[str, Any] | None] = {}
    for lang in {*existing, *meanings, primary}:
        before = existing.get(lang)
        doc = dict(before or {"target_type": entity_type.value, "target_id": target_id, "lang": lang})
        if lang == primary:
            doc.update(primary_text)
        if entity_type in (EntityType.kanji, EntityType.vocab):
            doc["meaning"] = meanings.get(lang, "")
        doc = TranslationDoc.model_validate(doc).model_dump(mode="json")
        if before is None or text_of(doc) != text_of(before):
            # Written now, against the entry as it is now.
            doc["source"] = digest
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


def in_language(
    entity_type: EntityType,
    stored: dict[str, Any],
    translations: dict[str, dict[str, Any]],
    lang: str,
    primary: str,
    languages: list[str],
) -> dict[str, Any]:
    """The composed document with ``lang``'s texts where :func:`join` puts the
    primary language's: what a pack in ``lang`` shows. A text missing in
    ``lang`` stays empty; nothing is borrowed from another language."""
    if is_combined(entity_type, stored):
        stored, docs = split(entity_type, stored, "entry", {}, primary)
        translations = {language: doc for language, doc in docs.items() if doc is not None}
    return join(entity_type, stored, translations, lang, languages)


def exported_in_language(
    entity_type: EntityType,
    exported: dict[str, Any],
    translations: dict[str, dict[str, Any]],
    lang: str,
    primary: str,
    languages: list[str],
) -> dict[str, Any]:
    """:func:`in_language` for an entry of the ``/export`` dump, which holds the
    composed document, given its translations from the same dump. An entry not
    split yet has none there; its own text is used."""
    base, own = split(entity_type, exported, "entry", {}, primary)
    texts = {language: doc for language, doc in own.items() if doc is not None}
    return join(entity_type, base, {**texts, **translations}, lang, languages)


# -- gaps ----------------------------------------------------------------------
@dataclass
class LanguageGaps:
    """How one entry stands in one language."""

    lang: str
    #: The essential text is there (:data:`ESSENTIAL`): the entry exists in this language.
    exists: bool
    #: Parts other languages have and this one lacks: ``meaning``, ``notes.0``,
    #: ``examples.2`` (by the entry's own order), ``lessons.<key>``, ``name``, ...
    missing: list[str] = field(default_factory=list)
    #: The entry changed since this text was written (:func:`source_digest`).
    outdated: bool = False
    #: Texts of parts the entry no longer has: ``examples:<sentence>``, ``lessons:<key>``, ``notes.3``.
    orphans: list[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return self.exists and not self.missing and not self.outdated


def _parts(entity_type: EntityType, base: dict[str, Any], doc: dict[str, Any] | None) -> tuple[list[str], list[str]]:
    """(parts of the entry ``doc`` has text for, ``doc``'s texts of parts the entry lacks)."""
    if not doc:
        return [], []
    filled: list[str] = []
    orphans: list[str] = []
    for name in ("meaning", "name", "description", "title", "attribution"):
        if name in _TEXT_FIELDS[entity_type] and doc.get(name):
            filled.append(name)
    if entity_type in (EntityType.kanji, EntityType.vocab):
        count = len(base.get("notes") or [])
        for i, note in enumerate(doc.get("notes") or []):
            if note.get("label") or note.get("text"):
                (filled if i < count else orphans).append(f"notes.{i}")
    if entity_type is EntityType.vocab:
        translated = _Matcher(doc.get("examples") or [], "text", "translation")
        for i, example in enumerate(base.get("examples") or []):
            if translated.take(example["text"]):
                filled.append(f"examples.{i}")
        orphans += [f"examples:{text}" for text in translated.left() if text]
    if entity_type is EntityType.collection:
        names = _Matcher(doc.get("lessons") or [], "key", "name")
        for lesson in base.get("lessons") or []:
            if names.take(lesson["key"]):
                filled.append(f"lessons.{lesson['key']}")
        orphans += [f"lessons:{key}" for key in names.left()]
    return filled, orphans


def gaps(
    entity_type: EntityType | str,
    base: dict[str, Any],
    translations: dict[str, dict[str, Any]],
    languages: list[str],
) -> dict[str, LanguageGaps]:
    """How an entry stands in each configured language.

    A part is missing in a language when another language has text for it:
    no language is the reference, so a word added in English shows up as
    missing in Czech just as the other way round.
    """
    entity_type = EntityType(entity_type)
    digest = source_digest(entity_type, base)
    filled: dict[str, list[str]] = {}
    orphans: dict[str, list[str]] = {}
    for lang in languages:
        filled[lang], orphans[lang] = _parts(entity_type, base, translations.get(lang))
    expected = list(dict.fromkeys(part for lang in languages for part in filled[lang]))
    out = {}
    for lang in languages:
        doc = translations.get(lang)
        have = set(filled[lang])
        out[lang] = LanguageGaps(
            lang=lang,
            exists=bool(doc and doc.get(ESSENTIAL[entity_type])),
            missing=[part for part in expected if part not in have],
            outdated=bool(doc and doc.get("source") and doc["source"] != digest),
            orphans=orphans[lang],
        )
    return out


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

    def left(self) -> list[str]:
        """Owners with texts nobody took."""
        return [owner for owner, texts in self._left.items() for _ in texts]


def _ordered(model: type[BaseModel], data: dict[str, Any]) -> dict[str, Any]:
    """Keys in the model's field order, as validation writes them: stored and
    composed documents serialise identically."""
    out = {name: data[name] for name in model.model_fields if name in data}
    out.update({k: v for k, v in data.items() if k not in out})
    return out
