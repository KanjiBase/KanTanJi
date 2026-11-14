"""Kana normalisation and answer comparison.

Used by the "type the reading" exercise: it normalises whatever the learner
typed, then aligns it against the expected reading so the client can highlight
exactly which characters are wrong.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

_KATAKANA_START = 0x30A1
_KATAKANA_END = 0x30F6
_KANA_OFFSET = 0x60  # katakana code point minus hiragana code point

# Hiragana plus the long-vowel mark, which shows up in loanword readings.
_TYPABLE_RE = re.compile(r"^[ぁ-ゖー]+$")
_KANJI_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
_IGNORED_CHARS = str.maketrans({"・": None, "･": None, " ": None, "　": None, "-": None})


def to_hiragana(text: str) -> str:
    """Convert every katakana character to its hiragana counterpart."""
    return "".join(
        chr(ord(char) - _KANA_OFFSET) if _KATAKANA_START <= ord(char) <= _KATAKANA_END else char
        for char in text
    )


def normalise_reading(text: str) -> str:
    """Fold a typed answer into the form used for comparison."""
    folded = unicodedata.normalize("NFKC", text).strip().lower()
    return to_hiragana(folded).translate(_IGNORED_CHARS)


def is_typable_reading(reading: str) -> bool:
    """True when a reading consists purely of kana a learner can type."""
    return bool(reading) and _TYPABLE_RE.match(reading) is not None


def is_typable_word(reading: str) -> bool:
    """True when a learner can type the reading: hiragana, or katakana (テレビ).

    The answer box writes hiragana and grading folds katakana, so a loanword's
    katakana reading is just as typable as a hiragana one.
    """
    return is_typable_reading(to_hiragana(reading))


def contains_kanji(text: str) -> bool:
    return _KANJI_RE.search(text) is not None


def is_kanji(char: str) -> bool:
    return bool(char) and _KANJI_RE.match(char) is not None


DiffStatus = Literal["match", "substitution", "missing", "extra"]


@dataclass
class DiffCell:
    """One aligned position between the typed answer and the expected reading.

    ``missing`` = the learner left a character out, ``extra`` = they typed one
    that does not belong.
    """

    status: DiffStatus
    expected: str | None
    actual: str | None


def diff_readings(actual: str, expected: str) -> tuple[int, list[DiffCell]]:
    """Levenshtein distance plus the alignment that produced it.

    Using edit distance rather than a position-by-position comparison means a
    single missing or extra character still counts as "one character off",
    which is what a learner would expect.
    """
    rows, cols = len(actual), len(expected)
    distances = [[0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows + 1):
        distances[i][0] = i
    for j in range(cols + 1):
        distances[0][j] = j

    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            cost = 0 if actual[i - 1] == expected[j - 1] else 1
            distances[i][j] = min(
                distances[i - 1][j] + 1,  # extra character in the answer
                distances[i][j - 1] + 1,  # missing character
                distances[i - 1][j - 1] + cost,
            )

    cells: list[DiffCell] = []
    i, j = rows, cols
    while i > 0 or j > 0:
        if i > 0 and j > 0 and actual[i - 1] == expected[j - 1] and distances[i][j] == distances[i - 1][j - 1]:
            cells.append(DiffCell("match", expected[j - 1], actual[i - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and j > 0 and distances[i][j] == distances[i - 1][j - 1] + 1:
            cells.append(DiffCell("substitution", expected[j - 1], actual[i - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and distances[i][j] == distances[i - 1][j] + 1:
            cells.append(DiffCell("extra", None, actual[i - 1]))
            i -= 1
        else:
            cells.append(DiffCell("missing", expected[j - 1], None))
            j -= 1

    cells.reverse()
    return distances[rows][cols], cells
