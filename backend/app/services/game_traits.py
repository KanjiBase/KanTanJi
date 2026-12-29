"""What a game may know of a session's items without learning their answers.

``kind`` repeats what choosing distractors already uses (they share the
prompt's kind), ``level`` is where the word stands in its course, and
``families`` tell which items share a kanji without naming it: the ids are
drawn afresh for every session, so they cannot be collected into a key.

The device computes the same (``frontend/src/games/api/local.ts``).
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Iterable

from app.exercises.base import lesson_lookup
from app.exercises.similarity import WordType, word_type
from app.models.deck import Deck, VocabItem
from app.models.game import WordKind
from app.services.kana import is_kanji

LEVELS = 5
_KINDS: dict[WordType, WordKind] = {
    "noun": "noun",
    "verb": "verb",
    "i_adjective": "adjective",
    "na_adjective": "adjective",
}


def kind_of(word: VocabItem) -> WordKind:
    return _KINDS[word_type(word)]


def course_levels(deck: Deck) -> Callable[[VocabItem], int]:
    """A word's level, 1 to ``LEVELS``: its lesson's place among the deck's
    lessons, or, for a word in no lesson, its own place among the deck's words."""
    lesson_of = lesson_lookup(deck)
    lessons = {lesson.key: place for place, lesson in enumerate(deck.lessons)}
    words = {word.id: place for place, word in enumerate(deck.vocab)}

    def level(word: VocabItem) -> int:
        lesson = lesson_of(word)
        if lesson in lessons:
            place, count = lessons[lesson], len(lessons)
        else:
            place, count = words.get(word.id, 0), max(1, len(words))
        return 1 + place * LEVELS // count

    return level


def kanji_of(word: VocabItem) -> list[str]:
    return [char for char in dict.fromkeys(word.surface) if is_kanji(char)]


def family_ids(characters: Iterable[str], draw: Callable[[], str] | None = None) -> dict[str, str]:
    """An opaque id for each kanji, unique within the session."""
    draw = draw or (lambda: "f" + secrets.token_hex(4))
    ids: dict[str, str] = {}
    taken: set[str] = set()
    for char in dict.fromkeys(characters):
        found = draw()
        while found in taken:
            found = draw()
        ids[char] = found
        taken.add(found)
    return ids
