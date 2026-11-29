"""Grading a typed test answer that has more than one right form.

A teacher's typed question has a model answer and, optionally:

* its **kana form** (学生 → がくせい), worked out when the test is saved;
* **extra accepted answers**, each either plain text or a regular expression.

Plain forms are graded the way the reading exercise is: normalised, compared
by edit distance, and one character off still earns half. A pattern either
matches the whole answer or it does not, so it earns full credit or nothing.

Patterns are written by teachers but run on the server whenever a paper is
handed in, so they go through the ``regex`` package with a timeout: Python's
own ``re`` cannot be interrupted, and one ``(a|aa)+$`` would stall the server.
"""

from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import regex

from app.services.generators.base import FULL_CREDIT, credit_for
from app.services.kana import DiffCell, diff_readings, normalise_reading, optional_forms

logger = logging.getLogger(__name__)

#: Longest pattern a teacher may save.
MAX_PATTERN_LENGTH = 200
#: Longer answers are never matched against a pattern.
MAX_MATCHED_LENGTH = 200
#: Extra accepted answers per question.
MAX_ACCEPTED_ANSWERS = 20
#: Seconds one pattern may spend on one answer before it counts as no match.
PATTERN_TIMEOUT = 0.05

#: Which form of the answer a typed answer was compared with.
MatchedBy = Literal["model", "kana", "accepted", "pattern"]


class PatternError(ValueError):
    """A teacher's pattern that cannot be used, with a reason to show them."""


@dataclass(frozen=True)
class AcceptedAnswer:
    text: str
    is_pattern: bool = False


@dataclass
class TypedGrade:
    #: 1, 0.5 or 0.
    credit: float
    #: The typed answer, normalised.
    answer: str
    #: The right answer to show the student: the plain form the answer was
    #: compared with, or the model answer when a pattern matched. Never a
    #: pattern.
    compared_with: str
    matched_by: MatchedBy
    #: Position in the accepted answers, for ``accepted`` and ``pattern``.
    matched_index: int | None
    diff: list[DiffCell]


def pattern_form(text: str) -> str:
    """The form both a pattern and an answer take before they are matched.

    Gentler than :func:`normalise_reading`, which deletes spaces and hyphens:
    a pattern such as ``first[- ]year`` needs to see them. NFKC turns the
    full-width characters a Japanese keyboard types (``（``, ``｜``) into
    ASCII. Katakana stays katakana, as it does everywhere else: the other kana
    is a mistake.
    """
    folded = unicodedata.normalize("NFKC", text)
    return " ".join(folded.split())


def typed_input_for(model: str) -> Literal["kana", "text"]:
    """How a student types the answer: in kana, or as plain text.

    The answer box normally turns romaji into kana as you type, which is right
    for がくせい or 学生 (an IME's kanji pass through) but makes "freshman"
    untypable. A model answer written in Latin letters gets a plain box.
    """
    folded = unicodedata.normalize("NFKC", model)
    return "text" if any("a" <= char.lower() <= "z" for char in folded) else "kana"


@lru_cache(maxsize=512)
def _compiled(source: str) -> regex.Pattern:
    return regex.compile(pattern_form(source), regex.IGNORECASE | regex.V0)


def _fullmatch(pattern: regex.Pattern, text: str) -> bool:
    if len(text) > MAX_MATCHED_LENGTH:
        return False
    try:
        return pattern.fullmatch(text, timeout=PATTERN_TIMEOUT) is not None
    except TimeoutError:
        logger.warning("Pattern %r timed out on an answer; counted as no match.", pattern.pattern)
        return False


def compile_pattern(source: str) -> regex.Pattern:
    """Compile a teacher's pattern, or say why it cannot be used."""
    if not source.strip():
        raise PatternError("the pattern is empty")
    if len(source) > MAX_PATTERN_LENGTH:
        raise PatternError(f"a pattern can be at most {MAX_PATTERN_LENGTH} characters")
    try:
        compiled = _compiled(source)
    except regex.error as exc:
        raise PatternError(f"not a valid regular expression ({exc})") from exc
    # `gakusei|` or `.*` accepts anything, which is almost always a slip.
    if _fullmatch(compiled, ""):
        raise PatternError("the pattern also matches an empty answer")
    return compiled


def matches_pattern(source: str, typed: str) -> bool:
    """True when the whole typed answer matches the pattern."""
    try:
        compiled = compile_pattern(source)
    except PatternError:
        # Checked when the test was saved; a pattern that no longer compiles
        # (a library upgrade, a row edited by hand) accepts nothing.
        logger.warning("Skipping a stored pattern that does not compile: %r", source)
        return False
    return _fullmatch(compiled, pattern_form(typed))


def grade_typed(
    typed: str,
    model: str,
    *,
    kana: str | None = None,
    accepted: list[AcceptedAnswer] | tuple[AcceptedAnswer, ...] = (),
) -> TypedGrade:
    """Grade one typed answer against every accepted form.

    1. An exact match with any plain form (model, kana, extra) is full credit.
    2. Otherwise a pattern matching the whole answer is full credit.
    3. Otherwise the nearest plain form decides: one character off is half.

    With only a model answer this is exactly the reading exercise's grading.
    """
    answer = normalise_reading(typed)

    plain: list[tuple[MatchedBy, int | None, str]] = [("model", None, model)]
    if kana:
        plain.append(("kana", None, kana))
    plain.extend(
        ("accepted", index, item.text)
        for index, item in enumerate(accepted)
        if not item.is_pattern
    )

    best: tuple[int, list[DiffCell], MatchedBy, int | None, str] | None = None
    for source, index, text in plain:
        distance, cells = diff_readings(answer, normalise_reading(text))
        if best is None or distance < best[0]:
            best = (distance, cells, source, index, text)
        if distance == 0:
            break
    assert best is not None  # the model answer is always there
    distance, cells, source, index, text = best

    if distance == 0:
        return TypedGrade(FULL_CREDIT, answer, text, source, index, cells)

    for position, item in enumerate(accepted):
        if item.is_pattern and matches_pattern(item.text, typed):
            # Nothing to line the answer up against, so it is shown as typed,
            # every character right.
            _, own = diff_readings(answer, answer)
            return TypedGrade(FULL_CREDIT, answer, model, "pattern", position, own)

    return TypedGrade(credit_for(distance), answer, text, source, index, cells)


def reading_answers(reading: str) -> tuple[str, list[AcceptedAnswer]]:
    """The model answer for a word's reading, and what else is right.

    A reading with an optional part, ``(お)みず``, is right both ways: the
    full form is the model (``おみず``), the one without is accepted (``みず``).
    """
    model, *rest = optional_forms(reading)
    return model, [AcceptedAnswer(text=form) for form in rest]


def grade_reading(typed: str, reading: str) -> TypedGrade:
    """The word → reading exercise's grading of one typed answer."""
    model, accepted = reading_answers(reading)
    return grade_typed(typed, model, accepted=accepted)
