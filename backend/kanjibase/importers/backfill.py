"""Add what older imports lost, without touching anything edited since.

Older versions of the sheet parser dropped data: rows with a stray cell were
skipped whole, minor readings (``onyomi-``) lost their importance, unknown
labels vanished and ``<br>`` stayed in notes as text. A plain re-import would
bring that back, but it also overwrites every sheet-owned field and so every
edit made in the app since.

The backfill only adds: it fills fields that are empty, marks readings that the
sheet calls minor while the database still has them as main ones, appends notes
the entry does not have yet and creates entries that are missing. A value that
is already there wins, even where it differs from the sheet; those cases are
listed in the report.
"""

from __future__ import annotations

import copy
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from kanjibase.db.models import ChangeOp
from kanjibase.domain import furigana
from kanjibase.domain.documents import EntityType, readings_of, validate_document
from kanjibase.domain.state import ContentState, Item
from kanjibase.importers.planner import Planner, _kana_word
from kanjibase.importers.sheet_rows import ParsedSheets, note_text
from kanjibase.services.proposals import ChangeInput

_SPACE = re.compile(r"\s+")


@dataclass
class BackfillPlan:
    changes: list[ChangeInput] = field(default_factory=list)
    #: What was added, per kind: ``{"notes": ["一: 備考", ...], ...}``.
    added: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    #: Sheet values left out because the database has a different one.
    kept: list[str] = field(default_factory=list)

    def summary(self) -> str:
        lines = [f"{kind}: {len(items)}" for kind, items in self.added.items()]
        lines.append(f"database values kept over the sheet: {len(self.kept)}")
        return "\n".join(lines)


def _same_text(text: str) -> str:
    return _SPACE.sub(" ", note_text(text)).strip()


def _same_meaning(a: str, b: str) -> bool:
    """Equal up to letter case and spacing (the app lower-cased many meanings)."""
    return _same_text(a).casefold() == _same_text(b).casefold()


class _Backfill:
    def __init__(self, state: ContentState, language: str) -> None:
        self.state = state
        self.language = language
        self.plan = BackfillPlan()

    def _emit(self, entity_type: EntityType, head: Item | None, data: dict[str, Any], label: str) -> None:
        try:
            valid = validate_document(entity_type, data)
        except ValidationError as exc:
            self.plan.kept.append(f"{label}: not valid, skipped ({exc.error_count()} errors)")
            return
        if head is None:
            self.plan.changes.append(ChangeInput(ChangeOp.create, entity_type, str(uuid.uuid4()), valid))
        elif validate_document(entity_type, head.data) != valid:
            self.plan.changes.append(ChangeInput(ChangeOp.update, entity_type, head.id, valid))

    def _meaning(self, data: dict[str, Any], sheet: dict[str, Any], label: str) -> None:
        wanted = sheet.get("meaning", {}).get(self.language)
        if not wanted:
            return
        meaning = dict(data.get("meaning") or {})
        if not meaning.get(self.language):
            meaning[self.language] = wanted
            data["meaning"] = meaning
            self.plan.added["meanings"].append(label)
        elif not _same_meaning(meaning[self.language], wanted):
            self.plan.kept.append(f"{label}: meaning {meaning[self.language]!r} (sheet: {wanted!r})")

    def _notes(self, data: dict[str, Any], sheet: dict[str, Any], label: str) -> None:
        notes = []
        for note in data.get("notes") or []:
            text = note_text(note["text"])
            if text != note["text"]:
                self.plan.added["line breaks"].append(label)
            notes.append({**note, "text": text})
        have = {_same_text(n["text"]) for n in notes}
        for note in sheet.get("notes", []):
            if _same_text(note["text"]) not in have:
                notes.append(copy.deepcopy(note))
                have.add(_same_text(note["text"]))
                self.plan.added["notes"].append(f"{label}: {note['label'] or '(no label)'}")
        data["notes"] = notes

    def _readings(self, data: dict[str, Any], sheet: dict[str, Any], label: str) -> None:
        for key in ("onyomi", "kunyomi"):
            mine = readings_of(data, key)
            theirs = sheet.get(key, [])
            if not mine:
                if theirs:
                    data[key] = copy.deepcopy(theirs)
                    self.plan.added["reading lists"].append(f"{label}: {key}")
                continue
            minor = {r["text"]: r["significance"] for r in theirs if r["significance"]}
            for reading in mine:
                if not reading["significance"] and reading["text"] in minor:
                    reading["significance"] = minor[reading["text"]]
                    self.plan.added["minor readings"].append(f"{label}: {reading['text']}")
            data[key] = mine
            missing = {r["text"] for r in theirs} - {r["text"] for r in mine}
            if missing:
                self.plan.kept.append(f"{label}: {key} without {'、'.join(sorted(missing))} (only in the sheet)")

    def kanji(self, parsed: ParsedSheets) -> None:
        for char in parsed.defined_kanji:
            sheet = parsed.kanji[char]
            head = self.state.kanji_by_char.get(char)
            if head is None:
                self.plan.added["kanji created"].append(char)
                self._emit(EntityType.kanji, None, sheet, char)
                continue
            data = copy.deepcopy(head.data)
            self._meaning(data, sheet, char)
            self._readings(data, sheet, char)
            self._notes(data, sheet, char)
            self._emit(EntityType.kanji, head, data, char)

    def vocab(self, parsed: ParsedSheets) -> None:
        # Renamed or moved words keep the Anki GUID they were imported with.
        by_guid = {w.data["anki_guid"]: w for w in self.state.vocab if w.data.get("anki_guid")}
        used: set[str] = set()
        buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for doc in parsed.vocab:
            buckets[doc["kanji"] if furigana.kanji_in(furigana.strip(doc["tango"])) else ""].append(doc)
        for char, sheet_words in buckets.items():
            if char:
                remaining = [w for w in self.state.vocab_by_kanji.get(char, []) if not _kana_word(w)]
            else:
                remaining = [w for w in self.state.vocab if _kana_word(w)]
            for sheet in sheet_words:
                label = f"{char or '-'} {furigana.strip(sheet['tango'])}"
                head = Planner._match([w for w in remaining if w.id not in used], sheet["tango"])
                if head is None:
                    head = by_guid.get(sheet.get("anki_guid") or "")
                    if head is not None and head.id in used:
                        head = None
                if head is None:
                    if sheet.get("anki_guid") in parsed.repaired_words:
                        self.plan.added["words created"].append(label)
                        self._emit(EntityType.vocab, None, sheet, label)
                    else:  # it was imported once, so it was deleted or reworded in the app since
                        self.plan.kept.append(f"{label}: word not in the database, not created")
                    continue
                used.add(head.id)
                data = copy.deepcopy(head.data)
                self._meaning(data, sheet, label)
                self._notes(data, sheet, label)
                self._emit(EntityType.vocab, head, data, label)


def plan_backfill(parsed: ParsedSheets, state: ContentState, *, language: str) -> BackfillPlan:
    backfill = _Backfill(state, language)
    backfill.kanji(parsed)
    backfill.vocab(parsed)
    return backfill.plan
