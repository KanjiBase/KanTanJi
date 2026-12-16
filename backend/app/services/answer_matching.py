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

A generated exercise can have more than one right answer too: a word written
the same as another in the deck (十分: じゅっぷん and じゅうぶん) is right read
either way (:func:`word_readings`).
"""

from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable, Iterable, Literal

import regex

from app.models.deck import VocabItem
from app.services.generators.base import FULL_CREDIT, credit_for
from app.services.kana import (
    DiffCell,
    diff_readings,
    is_typable_reading,
    normalise_reading,
    optional_forms,
)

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
    """One typed answer graded against a single reading."""
    model, accepted = reading_answers(reading)
    return grade_typed(typed, model, accepted=accepted)


# -- a word written the same as another -----------------------------------------
@dataclass(frozen=True)
class WordReading:
    """One way a written word is read, and what it means read that way.

    十分 is two words: じゅっぷん, "ten minutes", and じゅうぶん, "enough". The
    word → reading exercise shows only 十分, so either reading is right.
    """

    #: As the deck has it, optional part and all: ``(お)みず``.
    reading: str
    meaning: str

    @property
    def forms(self) -> list[str]:
        """The ways it is typed: ``(お)みず`` both with the お and without."""
        return optional_forms(self.reading)


def word_readings(
    prompt: VocabItem,
    vocab: Iterable[VocabItem],
    meaning: Callable[[VocabItem], str],
) -> list[WordReading]:
    """Every way the deck reads the word asked about.

    Its own reading first, then that of each other entry written the same, in
    deck order. The whole deck counts, not only the lessons being practised:
    じゅうぶん is a right reading of 十分 whichever lesson teaches it. Only
    readings a learner can type count, as for the word asked, and each once:
    the same word listed under each of its kanji is one reading.

    Mirrored by ``wordReadings`` in ``frontend/src/offline/readings.ts``.
    """
    readings = [WordReading(prompt.reading, meaning(prompt))]
    seen = {normalise_reading(form) for form in optional_forms(prompt.reading)}
    for item in vocab:
        if item.surface != prompt.surface or not is_typable_reading(item.reading):
            continue
        forms = {normalise_reading(form) for form in optional_forms(item.reading)}
        if forms <= seen:
            continue
        seen |= forms
        readings.append(WordReading(item.reading, meaning(item)))
    return readings


def word_reading_answers(readings: list[WordReading]) -> tuple[str, list[AcceptedAnswer]]:
    """The model answer and what else is right, over every reading of a word.

    The model is the first reading's full form. Then its form without the
    optional part, then each further reading's forms, in that order: when two
    are equally near a wrong answer, the earlier one is shown.
    """
    model, *shorter = readings[0].forms
    forms = [*shorter, *(form for reading in readings[1:] for form in reading.forms)]
    unique = [form for form in dict.fromkeys(forms) if form != model]
    return model, [AcceptedAnswer(text=form) for form in unique]


def grade_word_reading(typed: str, readings: list[WordReading]) -> TypedGrade:
    """The word → reading exercise's grading of one typed answer: right in
    any of the word's readings, and compared with the nearest one."""
    model, accepted = word_reading_answers(readings)
    return grade_typed(typed, model, accepted=accepted)


def readings_shown(readings: list[WordReading], compared_with: str | None) -> list[WordReading]:
    """The readings in the order shown once answered: the one the answer was
    compared with first, so its meaning goes with the diff, then the others."""
    target = normalise_reading(compared_with or "")
    for index, reading in enumerate(readings):
        if any(normalise_reading(form) == target for form in reading.forms):
            return [reading, *readings[:index], *readings[index + 1 :]]
    return list(readings)
