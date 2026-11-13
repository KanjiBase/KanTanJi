"""Decks from the original spreadsheet, exported as CSV.

The KanTanJi data used to live in Excel / Google Sheets, one row per kanji or
word, with no header: each row is a list of key/value pairs::

    kanji | 一 | imi | jedna, první | onyomi | イチ | kunyomi | ひと・つ
    kanji | 一 | tango | 一<いち>年<ねん>生<せい> | imi | prvák
    tango | あっさり | imi | lehce
    anchor | 味 | tango | あじわう | imi | vychutnat

A word written without kanji needs no ``kanji`` key and goes into the deck's
kana section; with an ``anchor`` it is filed under that kanji instead, as
KanjiBase files its kana words.

This module turns such rows into the deck document ``deck_io`` imports, so a
CSV goes into the database the same way a JSON file does. Only what a personal
deck holds is read: a kanji's readings and meaning, and its words with theirs.

The conventions are those of KanjiBase's importer
(``kanjibase/importers/sheet_rows.py``), which reads the same sheets into the
shared library: keys are case-insensitive, a leading ``$`` and a ``[md]``
prefix are ignored, trailing dashes (importance marks) are dropped, and
readings split on ``,`` or ``、`` with ``.`` written ``・``. It is a separate,
smaller reader rather than an import of that one, because the two servers
share no domain code (the library reaches this app over HTTP). The smoke test
reads the real sheet fixture with both and checks they agree.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from typing import Any

from app.services.deck_io import clean_labels, is_kanji_character
from app.services.furigana import parse_tango, surface_of
from app.services.kana import contains_kanji

#: The kana section's key while reading; written out as an empty ``kanji``.
_KANA = ""

#: Most a single paste or file may hold, as a guard on the request size.
MAX_ROWS = 20_000
#: Problems reported back; a file broken throughout says so in the count.
MAX_ISSUES = 50

_FORMAT_PREFIX = re.compile(r"^\s*\[[^\]]*?\]\s*")
_READING_SPLIT = re.compile(r"[,、]+")
#: Keys that may appear more than once in a row.
_REPEATABLE = {"onyomi", "kunyomi", "tsukaikata", "raberu", "tag"}
#: A word's tags: ``raberu`` as in KanjiBase's sheets, or ``tag``.
_TAG_KEYS = {"raberu", "tag"}
#: Rows of the original sheets that describe sets and lessons, not words.
_STRUCTURE_KEYS = {"setto", "subid", "radical"}


class DeckCsvError(ValueError):
    """The text is not a sheet this app can read at all."""


@dataclass(frozen=True)
class CsvIssue:
    #: 1-based, as a spreadsheet numbers its rows.
    row: int
    severity: str  # "error" (row skipped) | "warning" (row used, partly) | "info"
    message: str


@dataclass
class CsvDeck:
    #: The deck document: ``[{kanji, kunyomi, onyomi, vocab: [{tango, imi}]}]``.
    entries: list[dict[str, Any]]
    issues: list[CsvIssue]
    #: Every issue found, including those beyond ``MAX_ISSUES``.
    issue_count: int

    @property
    def kanji_count(self) -> int:
        """Kanji only: the kana section is not one."""
        return sum(1 for entry in self.entries if entry["kanji"] != _KANA)

    @property
    def kana_word_count(self) -> int:
        return sum(len(entry["vocab"]) for entry in self.entries if entry["kanji"] == _KANA)

    @property
    def word_count(self) -> int:
        return sum(len(entry["vocab"]) for entry in self.entries)


def read_rows(text: str) -> list[list[str]]:
    """Split CSV text into rows of cells.

    Excel writes ``;`` where the decimal mark is a comma (Czech settings) and
    ``,`` elsewhere; a tab-separated paste straight out of a spreadsheet is
    common too. Rows differ in length by design, which defeats
    ``csv.Sniffer``, so the most frequent candidate in the first lines wins.
    """
    text = text.lstrip("﻿")
    sample = text[:8192]
    delimiter = max(("\t", ";", ","), key=sample.count)
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    if len(rows) > MAX_ROWS:
        raise DeckCsvError(f"A sheet can have at most {MAX_ROWS} rows.")
    return rows


def _key(raw: str) -> str:
    key = raw.strip().lower()
    if key.startswith("$"):
        key = key[1:]
    key = _FORMAT_PREFIX.sub("", key)
    return key.rstrip("-").strip()


def _readings(value: str) -> list[str]:
    return [part.strip().replace(".", "・") for part in _READING_SPLIT.split(value) if part.strip()]


class _Reader:
    def __init__(self) -> None:
        self.entries: dict[str, dict[str, Any]] = {}
        self.defined: set[str] = set()
        self.issues: list[CsvIssue] = []
        self.structure_rows = 0
        self.replaced_characters = False

    def issue(self, row: int, severity: str, message: str) -> None:
        self.issues.append(CsvIssue(row, severity, message))

    def entry(self, character: str) -> dict[str, Any]:
        return self.entries.setdefault(
            character, {"kanji": character, "kunyomi": "", "onyomi": "", "imi": "", "vocab": []}
        )

    def character(self, row: int, value: str) -> str | None:
        if len(value) != 1:
            self.issue(row, "error", f"Kanji '{value}' must be a single character. Row skipped.")
            return None
        if not is_kanji_character(value):
            # A file saved as plain "CSV" from Excel loses every Japanese
            # character to "?"; say so once rather than on every row.
            if value == "?":
                self.replaced_characters = True
            self.issue(row, "error", f"'{value}' is not a kanji. Row skipped.")
            return None
        return value

    def read(self, row_number: int, row: list[str]) -> None:
        cells = [cell.strip() for cell in row if cell and cell.strip()]
        if not cells:
            return
        if len(cells) % 2:
            self.issue(row_number, "error", "Odd number of cells: every key needs a value. Row skipped.")
            return

        fields: list[tuple[str, str]] = []
        seen: set[str] = set()
        for index in range(0, len(cells), 2):
            key, value = _key(cells[index]), cells[index + 1]
            if not key:
                continue
            if key in seen and key not in _REPEATABLE:
                self.issue(row_number, "warning", f"Key '{key}' appears twice; the first value is used.")
                continue
            seen.add(key)
            fields.append((key, value))
        values = dict(reversed(fields))  # the first of any repeat wins

        if "tango" in values:
            self.word(row_number, values, fields)
        elif "kanji" in values:
            self.kanji(row_number, fields, values)
        elif seen & _STRUCTURE_KEYS or "id" in seen:
            self.structure_rows += 1
        else:
            self.issue(row_number, "error", "Row type not recognised (no 'kanji' or 'tango'). Row skipped.")

    def kanji(self, row: int, fields: list[tuple[str, str]], values: dict[str, str]) -> None:
        character = self.character(row, values["kanji"])
        if character is None:
            return
        if character in self.defined:
            self.issue(row, "warning", f"Kanji {character} is defined twice; the first row is kept.")
            return
        self.defined.add(character)
        entry = self.entry(character)
        entry["onyomi"] = ", ".join(r for key, value in fields if key == "onyomi" for r in _readings(value))
        entry["kunyomi"] = ", ".join(r for key, value in fields if key == "kunyomi" for r in _readings(value))
        # The kanji's own meaning; the library's can be taken instead at import.
        entry["imi"] = values.get("imi", "")

    def word(self, row: int, values: dict[str, str], fields: list[tuple[str, str]] = ()) -> None:
        if "imi" not in values:
            self.issue(row, "error", "Word rows need 'tango' and 'imi'. Row skipped.")
            return
        if "kanji" in values and "anchor" in values:
            self.issue(row, "error", "A word has either 'kanji' or 'anchor', not both. Row skipped.")
            return
        written_with_kanji = contains_kanji(surface_of(parse_tango(values["tango"])))
        if "kanji" in values:
            character = self.character(row, values["kanji"])
        elif written_with_kanji:
            reason = "an 'anchor' is for words written without kanji" if "anchor" in values else (
                "it is written with kanji"
            )
            self.issue(row, "error", f"Give this word a 'kanji': {reason}. Row skipped.")
            return
        elif "anchor" in values:
            # Taught alongside that kanji, as KanjiBase files it.
            character = self.character(row, values["anchor"])
        else:
            character = _KANA
        if character is None:
            return
        word = {"tango": values["tango"], "imi": values["imi"]}
        tags = clean_labels([tag for key, value in fields if key in _TAG_KEYS for tag in value.split(",")])
        if tags:
            word["labels"] = tags
        self.entry(character)["vocab"].append(word)

    def finish(self) -> CsvDeck:
        if self.replaced_characters:
            self.issues.insert(
                0,
                CsvIssue(
                    0,
                    "error",
                    "The Japanese text arrived as '?'. In Excel, save the sheet as "
                    "'CSV UTF-8 (comma delimited)' and import that file.",
                ),
            )
        if self.structure_rows:
            rows = "1 set or lesson row was" if self.structure_rows == 1 else (
                f"{self.structure_rows} set and lesson rows were"
            )
            self.issues.append(
                CsvIssue(0, "info", f"{rows} skipped: a sheet's lessons are not read. Arrange the kanji into lessons in the deck editor.")
            )
        # A kanji listed only for its readings has nothing to practise. The
        # kana section goes last.
        entries = sorted(
            (entry for entry in self.entries.values() if entry["vocab"]),
            key=lambda entry: entry["kanji"] == _KANA,
        )
        empty = len(self.entries) - len(entries)
        if empty:
            kanji = "1 kanji with no words was" if empty == 1 else f"{empty} kanji with no words were"
            self.issues.append(CsvIssue(0, "info", f"{kanji} left out."))
        return CsvDeck(entries=entries, issues=self.issues[:MAX_ISSUES], issue_count=len(self.issues))


def parse_deck_csv(text: str) -> CsvDeck:
    """Read an exported sheet into a deck document, collecting row problems."""
    if not text.strip():
        raise DeckCsvError("The sheet is empty.")
    reader = _Reader()
    for number, row in enumerate(read_rows(text), start=1):
        reader.read(number, row)
    return reader.finish()
