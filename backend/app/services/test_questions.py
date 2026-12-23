"""The questions a teacher writes: checked, and worked out for storing."""

from __future__ import annotations

from app.repositories.deck_repository import DeckRepository
from app.services.answer_matching import MAX_ACCEPTED_ANSWERS, PatternError, compile_pattern
from app.services.assessment_error import AssessmentError
from app.services.kana import contains_kanji, normalise_reading
from app.services.text_analyzer import TextAnalyzer

MAX_QUESTIONS = 100
#: The answer columns are String(128).
MAX_ANSWER_LENGTH = 128


async def checked_questions(questions: list[dict], decks: DeckRepository) -> list[dict]:
    """As they are stored, or ``AssessmentError``."""
    if not questions:
        raise AssessmentError("A test needs at least one question.")
    if len(questions) > MAX_QUESTIONS:
        raise AssessmentError(f"A test can hold at most {MAX_QUESTIONS} questions.")

    # One analyser for the whole paper, so the library is indexed once.
    analyzer = TextAnalyzer(decks)
    for index, item in enumerate(questions, start=1):
        prompt = (item.get("prompt") or "").strip()
        if not prompt:
            raise AssessmentError(f"Question {index} has no prompt.")
        item["prompt"] = prompt

        if float(item.get("points", 1.0)) <= 0:
            raise AssessmentError(f"Question {index} must be worth more than zero points.")

        if item.get("answer_type") == "text":
            expected = (item.get("expected_text") or "").strip()
            if not expected:
                raise AssessmentError(f"Question {index} needs an expected answer.")
            if len(expected) > MAX_ANSWER_LENGTH:
                raise AssessmentError(
                    f"Question {index}: the answer can be at most {MAX_ANSWER_LENGTH} characters."
                )
            item["expected_text"] = expected
            item["accepted_answers"] = _checked_accepted(index, item.get("accepted_answers"))
            item["kana_answer"] = await _kana_answer(index, item, expected, analyzer)
            item["options"] = []
        else:
            options = [o for o in item.get("options", []) if (o.get("text") or "").strip()]
            if len(options) < 2:
                raise AssessmentError(f"Question {index} needs at least two options.")
            if not any(o.get("is_correct") for o in options):
                raise AssessmentError(f"Question {index} has no correct option marked.")
            item["options"] = options
            item["expected_text"] = None
            item["kana_answer"] = None
            item["accepted_answers"] = []
    return questions


def _checked_accepted(index: int, rows: list[dict] | None) -> list[dict]:
    """The extra answers of question ``index``: trimmed, checked, deduplicated."""
    accepted: list[dict] = []
    seen: set[tuple[bool, str]] = set()
    for row_number, row in enumerate(rows or [], start=1):
        text = (row.get("text") or "").strip()
        if not text:
            continue  # the editor's spare row
        is_pattern = bool(row.get("is_pattern"))
        if is_pattern:
            try:
                compile_pattern(text)
            except PatternError as exc:
                raise AssessmentError(f"Question {index}, answer {row_number}: {exc}.") from exc
            key = (True, text)
        else:
            if len(text) > MAX_ANSWER_LENGTH:
                raise AssessmentError(
                    f"Question {index}, answer {row_number}: "
                    f"an answer can be at most {MAX_ANSWER_LENGTH} characters."
                )
            key = (False, normalise_reading(text))
            if not key[1]:
                continue
        if key in seen:
            continue
        seen.add(key)
        accepted.append({"text": text, "is_pattern": is_pattern})

    if len(accepted) > MAX_ACCEPTED_ANSWERS:
        raise AssessmentError(
            f"Question {index} can accept at most {MAX_ACCEPTED_ANSWERS} further answers."
        )
    return accepted


async def _kana_answer(
    index: int, item: dict, expected: str, analyzer: TextAnalyzer
) -> str | None:
    """The model answer in kana, when the teacher asked for it to be accepted.

    Kept as typed when the teacher wrote it, worked out from the library when
    they left it empty. A model answer with no kanji has no other form.
    """
    if not item.get("accept_kana") or not contains_kanji(expected):
        return None
    typed = (item.get("kana_answer") or "").strip()
    if typed:
        if contains_kanji(typed):
            raise AssessmentError(f"Question {index}: write the kana form without kanji.")
        if len(typed) > MAX_ANSWER_LENGTH:
            raise AssessmentError(
                f"Question {index}: the kana form can be at most {MAX_ANSWER_LENGTH} characters."
            )
        return typed
    form = await analyzer.kana_form(expected)
    if form.kana is None:
        raise AssessmentError(
            f"Question {index}: the reading of {'、'.join(form.unknown)} is not known; "
            "type the kana form."
        )
    return form.kana[:MAX_ANSWER_LENGTH]
