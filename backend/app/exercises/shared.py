"""What kind of mistake a practice answer was, for the two ways of answering."""

from __future__ import annotations

from app.exercises.base import Grade, GradeScope
from app.models.deck import RubySegment, VocabItem
from app.services.kana import normalise_reading, optional_forms
from app.services.mistakes import Classified, classify_choice, classify_typed


def classify_picked(item: VocabItem, picked: VocabItem | None, grade: Grade) -> Classified:
    """A choice, given the word whose option was picked."""
    if picked is not None and picked.surface == item.surface:
        picked = None
    return classify_choice(
        grade.credit,
        word=item.surface,
        reading=item.reading,
        picked_word=picked.surface if picked else None,
        picked_reading=picked.reading if picked else None,
    )


def classify_written(item: VocabItem, typed: str, grade: Grade, scope: GradeScope) -> Classified:
    return classify_typed(
        typed,
        grade.compared_with or item.reading,
        grade.credit,
        word=item.surface,
        segments=segments_read(item, grade.compared_with, scope.deck.vocab),
        readings=scope.kanji_readings,
    )


def segments_read(
    item: VocabItem, compared_with: str | None, vocab: list[VocabItem]
) -> list[RubySegment]:
    """The furigana of the reading a typed answer was compared with.

    The word's own, or, when the answer was compared with the reading of
    another entry written the same (十分 asked as じゅっぷん, answered near
    じゅうぶん), that entry's: so the mistake is still pinned on one kanji.
    """
    if compared_with:
        target = normalise_reading(compared_with)
        for word in (item, *vocab):
            if word.surface == item.surface and any(
                normalise_reading(form) == target for form in optional_forms(word.reading)
            ):
                return word.segments
    return item.segments
