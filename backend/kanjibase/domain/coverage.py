"""How much of an ordering exists in a language."""

from __future__ import annotations

from typing import Any

from kanjibase.domain.state import ContentState


def coverage_percent(state: ContentState, lessons: list[dict[str, Any]], language: str) -> float:
    """Share of the kanji and words in these lessons that have a meaning in ``language``.

    The same entries the Translations page counts. It decides publishing, and is
    the number the KanTanJi app shows on a course, so the two always agree.
    """
    chars = {char for lesson in lessons for char in lesson.get("kanji", [])}
    entries = [state.kanji_by_char[char] for char in chars if char in state.kanji_by_char]
    entries += [word for char in chars for word in state.vocab_by_kanji.get(char, [])]
    if not entries:
        return 0.0
    translated = sum(1 for entry in entries if (entry.data.get("meaning") or {}).get(language))
    return round(100 * translated / len(entries), 1)
