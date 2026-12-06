"""Bring the Genki I + II vocabulary into the database.

``kanjibase import-genki data/genki.csv`` reads the list (see
:func:`kanjibase.external.tag_sources.parse_genki`), finds each word in the
database and creates the ones that are missing:

* a word without kanji becomes a kana word with no anchor;
* a word with kanji is listed under the first of its kanji that has an entry
  (skipped when none has, unless ``--allow-orphans``), with furigana from
  JmdictFurigana, aligned run by run when the dictionary does not know the
  whole word (:func:`align_markup`);
* prefixes, suffixes and patterns (``〜語``, ``〜によると``) are never created,
  only reported.

New words carry the meanings from the list (Czech from the optional fifth
column, English from the third) and their ``genki:Lxx``
tags (plus JLPT / WaniKani tags when those lists are installed). Nothing that
exists is changed — tagging existing words is ``backfill-tags``.

The report also lists words that other lists place in a Genki lesson but
``genki.csv`` lacks, so the list itself can be completed by hand.
"""

from __future__ import annotations

import csv
import re
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from kanjibase.db.models import ChangeOp
from kanjibase.domain import furigana
from kanjibase.domain.documents import EntityType, legacy_anki_guid, validate_document
from kanjibase.domain.state import ContentState, Item
from kanjibase.domain.tagging import TagIndex, genki_tag, key_of, namespace_of, word_key
from kanjibase.external.reference import ReferenceData
from kanjibase.external.tag_sources import GenkiEntry, GenkiList
from kanjibase.importers.tags import tag_changes
from kanjibase.services.proposals import ChangeInput

FOUND = "in database"
CREATED = "created"
SKIPPED = "skipped"
MOVED = "moved"
EARLIER_ROW = "created from an earlier row"
REMOVED = "removed"


@dataclass
class GenkiRow:
    entry: GenkiEntry
    status: str
    detail: str = ""


@dataclass
class GenkiPlan:
    rows: list[GenkiRow] = field(default_factory=list)
    changes: list[ChangeInput] = field(default_factory=list)
    #: ``(spelling, reading, lessons)`` that other lists put in Genki but genki.csv lacks.
    possibly_missing: list[tuple[str, str, list[int]]] = field(default_factory=list)
    #: Parser notes: ``(row, message)``.
    issues: list[tuple[int, str]] = field(default_factory=list)
    #: Repair only: words an earlier run created that no Genki entry claimed (left as is).
    untouched: list[str] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        return dict(Counter(row.status for row in self.rows))

    def per_lesson(self) -> dict[int, Counter]:
        out: dict[int, Counter] = defaultdict(Counter)
        for row in self.rows:
            for lesson in row.entry.lessons:
                out[lesson][row.status] += 1
        return dict(sorted(out.items()))

    def summary(self) -> str:
        lines = [f"{status}: {count}" for status, count in sorted(self.counts().items())]
        lines.append(f"possibly missing from genki.csv: {len(self.possibly_missing)}")
        if self.untouched:
            lines.append(f"words from the earlier run left as is: {len(self.untouched)}")
        return "\n".join(lines)


_RUNS = re.compile(r"[一-龯㐀-䶿々〆〇]+|[^一-龯㐀-䶿々〆〇]+")


def align_markup(surface: str, reading: str, reference: ReferenceData) -> tuple[str | None, bool]:
    """Furigana markup for a word the dictionary does not list whole.

    The kana between kanji anchor the reading (``宝くじに当たる`` +
    ``たからくじにあたる`` -> 宝 = たから, 当 = あ); each kanji run then takes the
    dictionary's split if it knows the run, one reading per character for a
    single kanji, or one reading over the run. Returns ``(markup, sure)``;
    ``sure`` is ``False`` when a run had to be read as a whole. ``None`` when
    the kana do not line up.
    """
    reading = furigana.katakana_to_hiragana(reading)
    runs = _RUNS.findall(surface)
    pattern = "".join("(.+?)" if furigana.is_kanji(run[0]) else re.escape(furigana.katakana_to_hiragana(run)) for run in runs)
    match = re.fullmatch(pattern, reading)
    if match is None:
        return None, False
    parts, sure, groups = [], True, iter(match.groups())
    for run in runs:
        if not furigana.is_kanji(run[0]):
            parts.append(run)
            continue
        ruby = next(groups)
        known = reference.readings_of(run).get(ruby)
        if known is not None:
            parts.append(known)
        elif len(run) == 1:
            parts.append(f"{run}<{ruby}>")
        else:
            parts.append(f"<{run}><{ruby}>")
            sure = False
    return "".join(parts), sure


class _Importer:
    def __init__(self, state: ContentState, reference: ReferenceData, language: str, allow_orphans: bool) -> None:
        self.state = state
        self.allow_orphans = allow_orphans
        self.reference = reference
        self.language = language
        self.plan = GenkiPlan()
        self.by_key: dict[tuple[str, str], list[Item]] = defaultdict(list)
        for item in state.vocab:
            surface, reading = word_key(item.data["tango"])
            self.by_key[(surface, reading)].append(item)
        self.next_position: dict[str, int] = {
            char: max((w.data.get("position", 0) for w in words), default=-1) + 1
            for char, words in state.vocab_by_kanji.items()
        }
        self.word_count: Counter = Counter({char: len(words) for char, words in state.vocab_by_kanji.items()})
        self.next_kana_position = max((w.data.get("position", 0) for w in state.kana_words), default=-1) + 1
        self.created: set[tuple[str, str]] = set()
        #: One per row: the entry and the document planned for it (CREATED rows only).
        self.planned: list[tuple[GenkiEntry, dict[str, Any] | None]] = []

    def find(self, entry: GenkiEntry) -> Item | None:
        exact = key_of(entry.surface, entry.reading)
        for key in [exact, *entry.keys()]:
            if self.by_key.get(key):
                return self.by_key[key][0]
        return None

    def home_of(self, chars: list[str]) -> str | None:
        """The first of the word's kanji that has no words yet, else the first
        that has an entry: a kanji added for this word gets it (大丈夫 -> 丈,
        先輩 -> 輩), other words stay where earlier imports put such words."""
        known = [c for c in chars if c in self.state.kanji_by_char]
        if not known:
            return None
        return next((c for c in known if not self.word_count[c]), known[0])

    def _row(self, entry: GenkiEntry, status: str, detail: str, planned: dict[str, Any] | None = None) -> None:
        self.plan.rows.append(GenkiRow(entry, status, detail))
        self.planned.append((entry, planned))

    def add(self, entry: GenkiEntry) -> None:
        found = self.find(entry)
        if found is not None:
            return self._row(entry, FOUND, found.data["tango"])
        if entry.affix:
            return self._row(entry, SKIPPED, "prefix / suffix / pattern — add by hand if wanted")
        key = key_of(entry.surface, entry.reading)
        spelled = key_of(entry.kanji_spelling, entry.reading) if entry.kanji_spelling else key
        if spelled in self.created:
            return self._row(entry, FOUND, EARLIER_ROW)
        if not any(furigana.is_kana(c) or furigana.is_kanji(c) for c in entry.surface):  # LL
            return self._row(entry, SKIPPED, "spelled in Latin letters")

        doc: dict[str, Any] = {
            "meaning": {
                **({self.language: entry.translation} if entry.translation else {}),
                **({"en": entry.english} if entry.english else {}),
            },
            "labels": ["na"] if entry.na_adjective else [],
            "tags": [genki_tag(lesson) for lesson in entry.lessons],
            "notes": [{"label": "Genki", "text": note} for note in entry.notes if not note.startswith("readings ")],
        }
        detail = ""
        # Genki's kana words go under a kanji too when the list gives their kanji spelling.
        spelling = entry.kanji_spelling if entry.kana_only else entry.surface
        placed = False
        if spelling:
            chars = furigana.kanji_in(spelling)
            home = self.home_of(chars)
            if home is None and not entry.kana_only and self.allow_orphans:
                home = chars[0]
                detail = f"{home} has no kanji entry yet; "
            markup = self.reference.readings_of(spelling).get(furigana.katakana_to_hiragana(entry.reading))
            sure = True
            if markup is None:
                markup, sure = align_markup(spelling, entry.reading, self.reference)
            if home is None or markup is None:
                problem = f"none of {''.join(chars)} has a kanji entry" if home is None else "furigana unknown"
                if not entry.kana_only:
                    return self._row(entry, SKIPPED, problem + ("" if markup else " — add by hand"))
                detail = f"kept in kana ({spelling}: {problem}); "
            else:
                if not sure:
                    detail += "furigana over a whole kanji run, check it; "
                position = self.next_position.get(home, 0)
                self.next_position[home] = position + 1
                self.word_count[home] += 1
                doc.update(kanji=home, anchor=None, tango=markup, position=position)
                detail += f"listed under {home}"
                placed = True
        if not placed:
            doc.update(kanji=None, anchor=None, tango=entry.surface, position=self.next_kana_position)
            self.next_kana_position += 1
            detail += "kana word"
        doc["anki_guid"] = legacy_anki_guid(doc["kanji"], doc["tango"])
        try:
            valid = validate_document(EntityType.vocab, doc)
        except ValidationError as exc:
            return self._row(entry, SKIPPED, f"not valid: {exc.error_count()} errors")
        self.created.update([spelled, word_key(valid["tango"])])
        self.plan.changes.append(ChangeInput(ChangeOp.create, EntityType.vocab, str(uuid.uuid4()), valid))
        self._row(entry, CREATED, detail.strip(), valid)


def _same_senses(item: Item, entry: GenkiEntry) -> bool:
    """The copy was made from this entry: same English, or a merge of rows
    that included it (``near; Japanese buckwheat noodle`` for そば = near)."""
    english = (item.data.get("meaning") or {}).get("en") or ""
    if english == entry.english:
        return True
    parts = {p.strip().casefold() for p in english.split(";")}
    return bool(entry.english) and {p.strip().casefold() for p in entry.english.split(";")} <= parts


#: Fields a repair changes on a word an earlier run created.
_PLACEMENT = ("kanji", "anchor", "tango", "position")


def _repair(importer: _Importer, own: list[Item]) -> list[ChangeInput]:
    """Re-place the words an earlier run created (``own``) the way this run would.

    Each is matched to its Genki entry by spelling + reading *and* English
    meaning, so a word typed by hand is never taken for one. Then:

    * the entry matches a word that was there before -> the copy is deleted;
    * the entry would be created -> the copy is moved instead (kanji, spelling,
      position), keeping its meanings, tags and any later edits;
    * otherwise the copy is left alone.
    """
    by_key: dict[tuple[str, str], list[Item]] = defaultdict(list)
    for item in own:
        by_key[word_key(item.data["tango"])].append(item)
    creates = {id(c.data): c for c in importer.plan.changes}
    used: set[str] = set()
    changes: list[ChangeInput] = []
    for (entry, planned), row in zip(importer.planned, importer.plan.rows):
        keys = [key_of(entry.surface, entry.reading), *entry.keys()]
        if planned is not None:
            keys.append(word_key(planned["tango"]))
        copy = next(
            (
                item
                for key in keys
                for item in by_key.get(key, [])
                if item.id not in used and _same_senses(item, entry)
            ),
            None,
        )
        if copy is None:
            if planned is not None:
                changes.append(creates[id(planned)])
            continue
        used.add(copy.id)
        if row.status == FOUND:
            changes.append(ChangeInput(ChangeOp.delete, EntityType.vocab, copy.id, None))
            what = "an earlier row's word" if row.detail == EARLIER_ROW else f"{row.detail}, which was there before"
            row.status, row.detail = REMOVED, f"copy {copy.data['tango']} removed: same word as {what}"
        elif planned is not None:
            # A copy made from rows that are now separate words carries both
            # meanings: it takes this word's meaning and lessons.
            split = (copy.data.get("meaning") or {}).get("en") != entry.english
            fields = [*_PLACEMENT, "meaning", "labels"] if split else list(_PLACEMENT)
            if not split and all(copy.data.get(f) == planned.get(f) for f in ("kanji", "tango")):
                row.status, row.detail = FOUND, f"{copy.data['tango']} (placed right already)"
                continue
            moved = {**copy.data, **{f: planned[f] for f in fields}}
            if split:
                moved["tags"] = [t for t in copy.data.get("tags") or [] if namespace_of(t) != "genki"] + planned["tags"]
            changes.append(ChangeInput(ChangeOp.update, EntityType.vocab, copy.id, validate_document(EntityType.vocab, moved)))
            row.status = MOVED
            row.detail = f"{copy.data['tango']} -> {row.detail}" + ("; meaning split from a merged row" if split else "")
        else:
            row.detail += f"; earlier copy {copy.data['tango']} left as is"
    importer.plan.untouched = [item.data["tango"] for item in own if item.id not in used]
    return changes


def plan_genki_import(
    genki: GenkiList,
    state: ContentState,
    reference: ReferenceData,
    *,
    language: str,
    genki_hints: list[list[Any]] | None = None,
    tags: TagIndex | None = None,
    allow_orphans: bool = False,
    own: set[str] | None = None,
) -> GenkiPlan:
    """``allow_orphans``: list a word under its first kanji even when that kanji
    has no entry yet (the ``vocab.orphan`` check then asks for one).

    ``own``: ids of words an earlier run of this import created. They are
    planned as if absent, then moved or removed to match (:func:`_repair`)."""
    own = own or set()
    base = ContentState([item for item in state if item.id not in own]) if own else state
    importer = _Importer(base, reference, language, allow_orphans)
    importer.plan.issues = list(genki.issues)
    for entry in genki.entries:
        importer.add(entry)
    changes = _repair(importer, [item for item in state.vocab if item.id in own]) if own else importer.plan.changes
    importer.plan.changes = tag_changes(changes, tags)

    known = {key for entry in genki.entries for key in [key_of(entry.surface, entry.reading), *entry.keys()]}
    for surface, reading, lessons in genki_hints or []:
        if (surface, reading) not in known and (reading, reading) not in known:
            importer.plan.possibly_missing.append((surface, reading, list(lessons)))
    return importer.plan


def write_report(plan: GenkiPlan, path: Path) -> None:
    """One line per Genki word, then the words other lists say are missing."""
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["rows", "lessons", "spelling", "reading", "english", "translation", "status", "detail"])
        for row in plan.rows:
            e = row.entry
            out.writerow([" ".join(map(str, e.rows)), " ".join(map(str, e.lessons)), e.surface, e.reading, e.english, e.translation, row.status, row.detail])
        for surface, reading, lessons in plan.possibly_missing:
            out.writerow(["", " ".join(map(str, lessons)), surface, reading, "", "", "not in genki.csv", "other lists place it in Genki"])
        for number, message in plan.issues:
            out.writerow([number, "", "", "", "", "", "note", message])
