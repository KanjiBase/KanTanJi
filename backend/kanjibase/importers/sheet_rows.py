"""Parser for the KanTanJi sheet format (port of the old ``process_row``).

A sheet has no header. Each row is a list of key/value column pairs::

    kanji | 一 | imi | jedna, první | onyomi | イチ | kunyomi | ひと・つ
    kanji | 一 | tango | 一<いち>年<ねん>生<せい> | imi | prvák
    tango | あっさり | imi | lehce
    anchor | 味 | tango | あっさり | imi | lehce
    ID | 1 | setto | First 20 Kanji | subid | 3 | junban | 1 | IDS | 一, 二, 三

Conventions carried over from the old generator:

* keys are case-insensitive, a leading ``$`` is ignored;
* trailing dashes lower importance — ``tango-`` = 1, ``tango--`` = 2;
  ``kanji-`` / ``setto-`` hide the entry from published material;
* a ``[md]`` prefix marks a Markdown value (``[md]poznámka``);
* ``onyomi`` / ``kunyomi`` split on ``,`` or ``、``; ``.`` becomes ``・``;
* ``tsukaikata`` (repeatable) is an example sentence; its translation follows
  the last ``。``;
* a word without kanji needs no ``kanji`` key; ``anchor`` names the kanji it
  travels with. A ``kanji`` key is taken as written, so a kana spelling under
  it stays a word of that kanji for the checks to flag — likely a typo;
* unknown keys become notes.

Unlike the old script, problems are collected as :class:`RowIssue` objects with
row numbers instead of being printed, so the import preview can show them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from kanjibase.domain import furigana
from kanjibase.domain.documents import VOCAB_LABELS, legacy_anki_guid

FORMAT_PREFIX = re.compile(r"^\s*\[([^\]]*?)\]\s*")
READING_SPLIT = re.compile(r"[,、]+")


@dataclass(frozen=True)
class RowIssue:
    sheet: str
    row: int
    severity: str  # "error" | "warning" | "info"
    message: str
    cells: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "sheet": self.sheet,
            "row": self.row,
            "severity": self.severity,
            "message": self.message,
            "cells": list(self.cells),
        }


@dataclass
class ParsedSheets:
    #: char -> KanjiDoc-shaped dict, in first-seen order.
    kanji: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: VocabDoc-shaped dicts, in sheet order.
    vocab: list[dict[str, Any]] = field(default_factory=list)
    #: legacy dataset ID -> CollectionDoc-shaped dict.
    collections: dict[str, dict[str, Any]] = field(default_factory=dict)
    issues: list[RowIssue] = field(default_factory=list)
    #: Kanji that have a row of their own (others only appear via words).
    defined_kanji: set[str] = field(default_factory=set)


@dataclass
class _Field:
    key: str
    original_key: str
    value: str
    significance: int
    markdown: bool


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def split_example(text: str) -> dict[str, str]:
    """``今日は寒い。Dnes je zima.`` -> sentence + translation (split at the last ``。``)."""
    cut = text.rfind("。")
    if 0 <= cut < len(text) - 1:
        return {"text": text[: cut + 1].strip(), "translation": text[cut + 1 :].strip()}
    return {"text": text.strip(), "translation": ""}


def split_readings(value: str) -> list[str]:
    return [r.strip().replace(".", "・") for r in READING_SPLIT.split(value) if r.strip()]


class SheetParser:
    def __init__(self, *, language: str = "cs") -> None:
        self.language = language
        self.result = ParsedSheets()
        self._defined_kanji = self.result.defined_kanji
        self._positions: dict[str, int] = {}

    # -- public ----------------------------------------------------------
    def add_sheet(self, name: str, rows: Iterable[Sequence[Any]]) -> None:
        for index, row in enumerate(rows, start=1):
            self._row(name, index, row)

    def finish(self) -> ParsedSheets:
        for char in self.result.kanji:
            if char not in self._defined_kanji:
                self._issue("", 0, "warning", f"Kanji {char} has words but no kanji row of its own.")
        return self.result

    # -- rows ------------------------------------------------------------
    def _issue(self, sheet: str, row: int, severity: str, message: str, cells: Sequence[str] = ()) -> None:
        self.result.issues.append(RowIssue(sheet, row, severity, message, tuple(cells)))

    def _fields(self, sheet: str, index: int, cells: list[str]) -> list[_Field] | None:
        if len(cells) % 2:
            self._issue(sheet, index, "error", "Odd number of cells — every key needs a value. Row skipped.", cells)
            return None
        fields = []
        for i in range(0, len(cells), 2):
            original = cells[i]
            key = original.lower()
            if key.startswith("$"):
                key, original = key[1:], original[1:]
            markdown = False
            match = FORMAT_PREFIX.match(key)
            if match:
                fmt = match.group(1).strip().lower()
                key, original = key[match.end() :], original[match.end() :]
                if fmt in ("md", "markdown"):
                    markdown = True
                else:
                    self._issue(sheet, index, "warning", f"Unknown format [{fmt}] — value kept as plain text.", cells)
            stripped = key.rstrip("-")
            significance = len(key) - len(stripped)
            original = original.rstrip("-")
            if stripped:
                fields.append(_Field(stripped, original, cells[i + 1], significance, markdown))
        return fields

    def _row(self, sheet: str, index: int, row: Sequence[Any]) -> None:
        cells = [c for c in (_cell(v) for v in row) if c]
        if not cells:
            return
        fields = self._fields(sheet, index, cells)
        if fields is None:
            return
        by_key: dict[str, _Field] = {}
        for f in fields:
            if f.key in by_key and f.key not in ("onyomi", "kunyomi", "tsukaikata", "raberu"):
                self._issue(sheet, index, "error", f"Key '{f.key}' appears twice; the first value is used.", cells)
                continue
            by_key.setdefault(f.key, f)

        if "tango" in by_key:
            self._vocab_row(sheet, index, cells, fields, by_key)
        elif "kanji" in by_key:
            self._kanji_row(sheet, index, cells, fields, by_key)
        elif "radical" in by_key:
            self._issue(sheet, index, "info", "Radical rows are ignored — radicals come from KANJIDIC2.", cells)
        elif "subid" in by_key:
            self._lesson_row(sheet, index, cells, by_key)
        elif "setto" in by_key:
            self._collection_row(sheet, index, cells, by_key)
        else:
            self._issue(sheet, index, "error", "Row type not recognised (no kanji, tango, setto or subid).", cells)

    def _notes(self, fields: list[_Field], known: set[str]) -> list[dict[str, Any]]:
        return [
            {"label": f.original_key, "text": f.value, "format": "markdown" if f.markdown else "plain"}
            for f in fields
            if f.key not in known
        ]

    def _kanji_char(self, sheet: str, index: int, cells: list[str], value: str) -> str | None:
        if len(value) != 1:
            self._issue(sheet, index, "error", f"Kanji '{value}' must be a single character. Row skipped.", cells)
            return None
        return value

    def _ensure_kanji(self, char: str) -> dict[str, Any]:
        return self.result.kanji.setdefault(
            char, {"char": char, "meaning": {}, "onyomi": [], "kunyomi": [], "significance": 0, "notes": []}
        )

    def _kanji_row(self, sheet, index, cells, fields, by_key) -> None:
        char = self._kanji_char(sheet, index, cells, by_key["kanji"].value)
        if char is None:
            return
        if char in self._defined_kanji:
            self._issue(sheet, index, "error", f"Kanji {char} is defined twice; the first definition is kept.", cells)
            return
        self._defined_kanji.add(char)
        doc = self._ensure_kanji(char)
        if "imi" in by_key:
            doc["meaning"] = {self.language: by_key["imi"].value}
        doc["onyomi"] = [r for f in fields if f.key == "onyomi" for r in split_readings(f.value)]
        doc["kunyomi"] = [r for f in fields if f.key == "kunyomi" for r in split_readings(f.value)]
        doc["significance"] = by_key["kanji"].significance
        doc["notes"] = self._notes(fields, {"kanji", "imi", "onyomi", "kunyomi", "ref", "strokes"})

    def _vocab_row(self, sheet, index, cells, fields, by_key) -> None:
        tango = by_key["tango"].value
        has_kanji = bool(furigana.kanji_in(furigana.strip(tango)))
        if "imi" not in by_key or ("kanji" not in by_key and has_kanji):
            self._issue(sheet, index, "error", "Word rows need both 'kanji' and 'imi'. Row skipped.", cells)
            return
        if "kanji" in by_key and "anchor" in by_key:
            self._issue(sheet, index, "error", "Word rows take 'kanji' or 'anchor', not both. Row skipped.", cells)
            return
        host = by_key.get("kanji") or by_key.get("anchor")
        char = None
        if host is not None:
            char = self._kanji_char(sheet, index, cells, host.value)
            if char is None:
                return
            self._ensure_kanji(char)
        labels = []
        for f in fields:
            if f.key != "raberu":
                continue
            if f.value not in VOCAB_LABELS:
                self._issue(sheet, index, "warning", f"Unknown label '{f.value}' dropped.", cells)
            elif f.value not in labels:
                labels.append(f.value)
        position = self._positions.get(char or "", 0)
        self._positions[char or ""] = position + 1
        self.result.vocab.append(
            {
                "kanji": char if "kanji" in by_key else None,
                "anchor": char if "anchor" in by_key else None,
                "tango": tango,
                "meaning": {self.language: by_key["imi"].value},
                "labels": labels,
                "examples": [split_example(f.value) for f in fields if f.key == "tsukaikata"],
                "significance": by_key["tango"].significance,
                "position": position,
                "notes": self._notes(fields, {"kanji", "anchor", "tango", "imi", "raberu", "tsukaikata", "ref"}),
                "anki_guid": legacy_anki_guid(char if "kanji" in by_key else None, tango),
            }
        )

    def _collection_id(self, sheet, index, cells, by_key) -> str | None:
        if "id" not in by_key:
            self._issue(sheet, index, "error", "Set rows need an 'ID'. Row skipped.", cells)
            return None
        return by_key["id"].value

    def _ensure_collection(self, legacy_id: str) -> dict[str, Any]:
        return self.result.collections.setdefault(
            legacy_id,
            {"name": f"Collection {legacy_id}", "description": "", "legacy_id": legacy_id, "lessons": [], "published": True},
        )

    def _collection_row(self, sheet, index, cells, by_key) -> None:
        legacy_id = self._collection_id(sheet, index, cells, by_key)
        if legacy_id is None:
            return
        doc = self._ensure_collection(legacy_id)
        if doc.get("_named"):
            self._issue(sheet, index, "error", f"Set {legacy_id} is defined twice; the first definition is kept.", cells)
            return
        doc["_named"] = True
        doc["name"] = by_key["setto"].value
        doc["description"] = by_key["kijutsu"].value if "kijutsu" in by_key else ""
        doc["published"] = by_key["setto"].significance == 0

    def _lesson_row(self, sheet, index, cells, by_key) -> None:
        legacy_id = self._collection_id(sheet, index, cells, by_key)
        if legacy_id is None:
            return
        doc = self._ensure_collection(legacy_id)
        key = by_key["subid"].value
        if any(lesson["key"] == key for lesson in doc["lessons"]):
            self._issue(sheet, index, "error", f"Lesson {key} of set {legacy_id} is defined twice.", cells)
            return
        order = 0
        if "junban" in by_key:
            try:
                order = int(by_key["junban"].value)
            except ValueError:
                self._issue(sheet, index, "warning", f"Order (junban) '{by_key['junban'].value}' is not a number.", cells)
        kanji = [c.strip() for c in by_key["ids"].value.split(",") if c.strip()] if "ids" in by_key else []
        setto = by_key.get("setto")
        doc["lessons"].append(
            {
                "key": key,
                "name": setto.value if setto else key,
                "order": order,
                "kanji": kanji,
                "hidden": bool(setto and setto.significance) or by_key["subid"].significance > 0,
            }
        )


def parse_sheets(sheets: dict[str, Iterable[Sequence[Any]]], *, language: str = "cs") -> ParsedSheets:
    parser = SheetParser(language=language)
    for name, rows in sheets.items():
        parser.add_sheet(name, rows)
    result = parser.finish()
    for doc in result.collections.values():
        doc.pop("_named", None)
        doc["lessons"].sort(key=lambda lesson: lesson["order"])
    return result
