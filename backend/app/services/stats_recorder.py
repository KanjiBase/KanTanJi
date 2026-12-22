"""Writing down every graded answer, for the statistics.

Called wherever the server grades: a practice session synced from a device
(``SyncService``) and a session graded on the server — a test handed in, or
online practice (``api/v1/quiz.py``). Each answer becomes one ``AnswerEvent``
with what was asked, what was given, the credit, and what kind of mistake it
was (``app.services.mistakes``).

Nothing is graded here: the credit and the form an answer was compared with
come from the grader, so the statistics can never disagree with the score.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models
from app.models.deck import Deck, RubySegment, VocabItem
from app.services.kana import normalise_reading, optional_forms
from app.services.mistakes import Classified, classify_choice, classify_typed, kanji_of

if TYPE_CHECKING:
    from app.models.sync import PracticeAnswer
    from app.services.generators.base import GeneratedQuestion
    from app.services.quiz_service import QuizSession

#: The longest answer kept; the sync accepts no longer one anyway.
MAX_GIVEN = 200


@dataclass
class GradedAnswer:
    """One answer of a synced session, as the sync graded it."""

    answer: "PracticeAnswer"
    item: VocabItem
    credit: float
    #: The form a typed answer was compared with (the reading, or a synonym).
    compared_with: str | None = None


class StatsRecorder:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- practice synced from a device ---------------------------------------
    async def practice(
        self,
        *,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        deck: Deck,
        mode: str,
        language: str | None,
        graded: list[GradedAnswer],
        answered_at: datetime,
        assignment_id: uuid.UUID | None,
    ) -> None:
        readings = {
            entry.kanji: [*entry.onyomi, *entry.kunyomi] for entry in deck.entries if entry.kanji
        }
        by_surface: dict[str, VocabItem] = {}
        by_meaning: dict[str, VocabItem] = {}
        for word in deck.vocab:
            by_surface.setdefault(word.surface, word)
            by_meaning.setdefault(_meaning(word.meaning_in(language)), word)

        kb_ids = await self._kb_ids([entry.item.id for entry in graded])
        for entry in graded:
            item, answer = entry.item, entry.answer
            if mode in ("tango_to_imi", "imi_to_tango"):
                if mode == "imi_to_tango":
                    given = (answer.chosen_word or "").strip()
                    picked = by_surface.get(given)
                else:
                    given = (answer.chosen_meaning or "").strip()
                    picked = by_meaning.get(_meaning(given))
                if picked is not None and picked.surface == item.surface:
                    picked = None
                classified = classify_choice(
                    entry.credit,
                    word=item.surface,
                    reading=item.reading,
                    picked_word=picked.surface if picked else None,
                    picked_reading=picked.reading if picked else None,
                )
            else:
                given = answer.text or ""
                classified = classify_typed(
                    given,
                    entry.compared_with or item.reading,
                    entry.credit,
                    word=item.surface,
                    segments=_segments_read(item, entry.compared_with, deck.vocab),
                    readings=readings,
                )
            self._add(
                user_id=user_id,
                answered_at=answered_at,
                source="homework" if assignment_id else "practice",
                attempt_id=attempt_id,
                deck_id=deck.db_id,
                assignment_id=assignment_id,
                mode=mode,
                item=item,
                language=language,
                credit=entry.credit,
                given=given,
                classified=classified,
                kb_entity_id=kb_ids.get(item.id),
            )
        await self._session.flush()

    # -- sessions graded on the server -----------------------------------------
    async def session(
        self,
        *,
        user_id: uuid.UUID,
        session: "QuizSession",
        answered_at: datetime,
        deck_db_id: uuid.UUID | None = None,
    ) -> None:
        """Every answered question of a server-side session.

        A test's questions were written by hand, so there is no word behind
        them: the prompt stands in for one, and the kanji are those of the
        prompt and of the right answer.
        """
        from app.services.quiz_service import TEST_MODE

        attempt_id = uuid.uuid4()
        assignment_id = _uuid(session.assignment_id)
        is_test = session.mode == TEST_MODE
        test_id = _uuid(session.deck_id) if is_test else None
        kb_ids = {} if is_test else await self._kb_ids([q.prompt.id for q in session.questions])

        for question in session.questions:
            if not question.answered:
                continue
            prompt = question.prompt
            right = next(
                (o.text for o in question.options if o.id == question.correct_option_id), ""
            )
            given, classified = classify_question(question, mode=session.mode, is_test=is_test)
            self._add(
                user_id=user_id,
                answered_at=answered_at,
                source="homework" if assignment_id else ("test" if is_test else "practice"),
                attempt_id=attempt_id,
                deck_id=deck_db_id,
                assignment_id=assignment_id,
                test_id=test_id,
                question_id=_uuid(question.id) if is_test else None,
                mode=session.mode,
                item=prompt,
                language=session.language,
                credit=question.credit,
                given=given,
                classified=classified,
                is_test=is_test,
                answer=(question.expected_text or right) if is_test else None,
                extra_kanji=f"{question.expected_text or ''}{right}" if is_test else "",
                kb_entity_id=kb_ids.get(prompt.id),
            )
        await self._session.flush()

    async def _kb_ids(self, vocab_ids: list[str]) -> dict[str, str]:
        """KanjiBase's id of each word, where it has one.

        Looked up here rather than carried on ``VocabItem``, which every device
        downloads: only the statistics need it, to count the same KanjiBase
        word as one in every deck it appears in.
        """
        ids = [parsed for parsed in (_uuid(value) for value in vocab_ids) if parsed]
        if not ids:
            return {}
        rows = await self._session.execute(
            select(models.VocabItem.id, models.VocabItem.kb_entity_id).where(
                models.VocabItem.id.in_(ids), models.VocabItem.kb_entity_id.is_not(None)
            )
        )
        return {str(vocab_id): kb_id for vocab_id, kb_id in rows}

    # -- the row -------------------------------------------------------------
    def _add(
        self,
        *,
        user_id: uuid.UUID,
        answered_at: datetime,
        source: str,
        attempt_id: uuid.UUID,
        deck_id: uuid.UUID | None,
        assignment_id: uuid.UUID | None,
        mode: str,
        item: VocabItem,
        language: str | None,
        credit: float,
        given: str,
        classified: Classified,
        test_id: uuid.UUID | None = None,
        question_id: uuid.UUID | None = None,
        is_test: bool = False,
        answer: str | None = None,
        extra_kanji: str = "",
        kb_entity_id: str | None = None,
    ) -> None:
        self._session.add(
            models.AnswerEvent(
                user_id=user_id,
                answered_at=answered_at,
                source=source,
                attempt_id=attempt_id,
                deck_id=deck_id,
                assignment_id=assignment_id,
                test_id=test_id,
                question_id=question_id,
                mode=mode,
                vocab_id=None if is_test else _uuid(item.id),
                kb_entity_id=kb_entity_id,
                word=item.surface,
                # A test: the model answer, and the note under the prompt.
                reading=(answer or "") if is_test else item.reading,
                meaning=item.imi if is_test else item.meaning_in(language),
                kanji=kanji_of(item.surface, extra_kanji),
                blamed=classified.blamed,
                credit=max(0.0, min(1.0, float(credit))),
                given=given[:MAX_GIVEN],
                mistakes=classified.mistakes,
                confused_with=classified.confused_with,
            )
        )


def classify_question(
    question: "GeneratedQuestion", *, mode: str, is_test: bool
) -> tuple[str, Classified]:
    """What was given for one answered question of a server-side session, and
    what kind of mistake it was.

    Shared by the statistics and by the paper a student reads back
    (``app.services.test_review``), so the two never disagree.
    """
    prompt = question.prompt
    right = next((o.text for o in question.options if o.id == question.correct_option_id), "")
    if question.answer_type == "choice":
        given = next((o.text for o in question.options if o.id == question.answered_option_id), "")
        if is_test:
            # The options are just text, so there is no word to name.
            classified = (
                Classified()
                if question.credit >= 1
                else Classified(["other_choice"], kanji_of(prompt.surface, right))
            )
        else:
            classified = classify_choice(
                question.credit,
                word=prompt.surface,
                reading=prompt.reading,
                picked_word=given if mode == "imi_to_tango" else None,
            )
        return given, classified
    given = question.answered_text or ""
    compared = question.shown_answer or question.expected_text or ""
    classified = classify_typed(
        given,
        compared,
        question.credit,
        word=prompt.surface,
        segments=None if is_test else prompt.segments,
        extra_kanji=f"{question.expected_text or ''}{right}" if is_test else "",
    )
    return given, classified


def _segments_read(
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


def _meaning(value: str) -> str:
    """Meanings compared the way the sync compares them."""
    return " ".join(value.lower().split())


def _uuid(value: str | None) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None
