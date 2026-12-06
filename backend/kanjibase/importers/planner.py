"""Turn parsed sheets into proposed changes against the current data.

An import never writes directly: it produces the creates/updates/deletes that
would make the database match the sheet, and those become an ordinary
proposal. The sheet only owns the fields it can express — a re-import keeps
English meanings, radical overrides, attached assets, tags and, crucially, each
word's Anki GUID.

Modes:

* ``merge`` (default) — add and update; never delete.
* ``mirror`` — additionally delete what the sheet no longer contains: words of
  imported kanji, kana words, kanji, and collections with a sheet ID.
"""

from __future__ import annotations

import copy
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import ValidationError

from kanjibase.db.models import ChangeOp
from kanjibase.domain import furigana
from kanjibase.domain.documents import EntityType, validate_document
from kanjibase.domain.slugs import section_slugs, slugify
from kanjibase.domain.state import ContentState, Item
from kanjibase.domain.tagging import TagIndex
from kanjibase.importers.sheet_rows import ParsedSheets, RowIssue
from kanjibase.services.proposals import ChangeInput

Mode = Literal["merge", "mirror"]

KANJI_FIELDS = ("onyomi", "kunyomi", "significance", "notes")
VOCAB_FIELDS = ("kanji", "anchor", "tango", "labels", "examples", "significance", "position", "notes")
COLLECTION_FIELDS = ("name", "description", "lessons", "published")


@dataclass
class ImportPlan:
    changes: list[ChangeInput] = field(default_factory=list)
    issues: list[RowIssue] = field(default_factory=list)
    unchanged: int = 0

    def stats(self) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = defaultdict(lambda: {"create": 0, "update": 0, "delete": 0})
        for change in self.changes:
            out[change.entity_type.value][change.op.value] += 1
        return {"changes": dict(out), "unchanged": {"total": self.unchanged}}


def _sheet_owned(head: dict[str, Any], sheet: dict[str, Any], fields: tuple[str, ...], language: str) -> dict[str, Any]:
    merged = copy.deepcopy(head)
    for name in fields:
        if name in sheet:
            merged[name] = copy.deepcopy(sheet[name])
    if "meaning" in sheet:
        meaning = dict(merged.get("meaning", {}))
        if language in sheet["meaning"]:
            meaning[language] = sheet["meaning"][language]
        else:
            meaning.pop(language, None)
        merged["meaning"] = meaning
    return merged


def _with_slugs(data: dict[str, Any], head: Item | None) -> dict[str, Any]:
    """Sheets have no slugs: keep existing ones by section key, name the new."""
    known = {lesson["key"]: lesson.get("slug") for lesson in head.data.get("lessons", [])} if head else {}
    lessons = [{**lesson, "slug": known.get(lesson["key"])} for lesson in data.get("lessons", [])]
    assigned = section_slugs(lessons)
    for lesson in lessons:
        if lesson["key"] not in known:
            lesson["slug"] = assigned.get(lesson["key"])
    return {**data, "lessons": lessons}


def _reading_key(tango: str) -> tuple[str, str]:
    parsed = furigana.parse(tango)
    return parsed.surface, furigana.katakana_to_hiragana(parsed.reading)


def _kana_word(item: Item) -> bool:
    return not furigana.kanji_in(furigana.strip(item.data["tango"]))


class Planner:
    def __init__(self, state: ContentState, *, language: str, mode: Mode = "merge") -> None:
        self.state = state
        self.language = language
        self.mode = mode
        self.plan = ImportPlan()

    def _valid(self, entity_type: EntityType, data: dict[str, Any], label: str) -> dict[str, Any] | None:
        try:
            return validate_document(entity_type, data)
        except ValidationError as exc:
            message = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors(include_url=False))
            self.plan.issues.append(RowIssue("", 0, "error", f"{label} skipped — {message}"))
            return None

    def _emit(self, entity_type: EntityType, head: Item | None, data: dict[str, Any] | None) -> None:
        if data is None:
            if head is not None:
                self.plan.changes.append(ChangeInput(ChangeOp.delete, entity_type, head.id))
            return
        if head is None:
            self.plan.changes.append(ChangeInput(ChangeOp.create, entity_type, str(uuid.uuid4()), data))
        elif validate_document(entity_type, head.data) != data:
            self.plan.changes.append(ChangeInput(ChangeOp.update, entity_type, head.id, data))
        else:
            self.plan.unchanged += 1

    # -- entities --------------------------------------------------------
    def kanji(self, parsed: ParsedSheets) -> None:
        for char, sheet_doc in parsed.kanji.items():
            head = self.state.kanji_by_char.get(char)
            if head is not None and char not in parsed.defined_kanji:
                continue  # only mentioned by words; leave the existing entry alone
            if head is None:
                data = sheet_doc
            else:
                data = _sheet_owned(head.data, sheet_doc, KANJI_FIELDS, self.language)
            valid = self._valid(EntityType.kanji, data, f"Kanji {char}")
            if valid is not None:
                self._emit(EntityType.kanji, head, valid)
        if self.mode == "mirror":
            for char, head in self.state.kanji_by_char.items():
                if char not in parsed.kanji:
                    self._emit(EntityType.kanji, head, None)
                    for word in self.state.vocab_by_kanji.get(char, []):
                        if not _kana_word(word):  # those may just move anchor; vocab() decides
                            self._emit(EntityType.vocab, word, None)

    def vocab(self, parsed: ParsedSheets) -> None:
        by_kanji: dict[str, list[dict[str, Any]]] = defaultdict(list)
        # Words spelled in kana share one bucket, keyed "": moving one between
        # anchors, or from a kanji to an anchor, must update it, not replace it.
        kana: list[dict[str, Any]] = []
        for doc in parsed.vocab:
            if furigana.kanji_in(furigana.strip(doc["tango"])):
                by_kanji[doc["kanji"]].append(doc)
            else:
                kana.append(doc)
        if kana or self.mode == "mirror":
            by_kanji[""] = kana
        for char, sheet_words in by_kanji.items():
            if char:
                remaining = [w for w in self.state.vocab_by_kanji.get(char, []) if not _kana_word(w)]
            else:
                remaining = [w for w in self.state.vocab if _kana_word(w)]
            for sheet_doc in sheet_words:
                head = self._match(remaining, sheet_doc["tango"])
                if head is not None:
                    remaining.remove(head)
                    data = _sheet_owned(head.data, sheet_doc, VOCAB_FIELDS, self.language)
                    data["anki_guid"] = head.data.get("anki_guid") or sheet_doc.get("anki_guid")
                else:
                    data = sheet_doc
                valid = self._valid(EntityType.vocab, data, f"Word {furigana.strip(sheet_doc['tango'])}")
                if valid is not None:
                    self._emit(EntityType.vocab, head, valid)
            if self.mode == "mirror":
                for head in remaining:
                    self._emit(EntityType.vocab, head, None)

    @staticmethod
    def _match(candidates: list[Item], tango: str) -> Item | None:
        """Exact markup first, then same word and reading, then same spelling."""
        for item in candidates:
            if item.data["tango"] == tango:
                return item
        key = _reading_key(tango)
        for item in candidates:
            if _reading_key(item.data["tango"]) == key:
                return item
        surface = key[0]
        same = [i for i in candidates if furigana.strip(i.data["tango"]) == surface]
        return same[0] if len(same) == 1 else None

    def collections(self, parsed: ParsedSheets) -> None:
        heads = {i.data.get("legacy_id"): i for i in self.state.collections if i.data.get("legacy_id")}
        taken = {i.data["slug"] for i in self.state.collections if i.data.get("slug")}
        for legacy_id, sheet_doc in parsed.collections.items():
            head = heads.get(legacy_id)
            data = sheet_doc if head is None else _sheet_owned(head.data, sheet_doc, COLLECTION_FIELDS, self.language)
            data = _with_slugs(data, head)
            if head is None and (slug := slugify(data["name"])) and slug not in taken:
                taken.add(slug)
                data["slug"] = slug
            valid = self._valid(EntityType.collection, data, f"Collection {sheet_doc['name']}")
            if valid is not None:
                self._emit(EntityType.collection, head, valid)
        if self.mode == "mirror":
            for legacy_id, head in heads.items():
                if legacy_id not in parsed.collections:
                    self._emit(EntityType.collection, head, None)


def plan_import(
    parsed: ParsedSheets,
    state: ContentState,
    *,
    language: str,
    mode: Mode = "merge",
    tags: TagIndex | None = None,
) -> ImportPlan:
    """``tags``: the reference lists; created and updated entries get their
    Genki / JLPT / WaniKani tags (only added, see :mod:`kanjibase.importers.tags`)."""
    from kanjibase.importers.tags import tag_changes

    planner = Planner(state, language=language, mode=mode)
    planner.plan.issues.extend(parsed.issues)
    planner.kanji(parsed)
    planner.vocab(parsed)
    planner.collections(parsed)
    planner.plan.changes = tag_changes(planner.plan.changes, tags)
    return planner.plan
