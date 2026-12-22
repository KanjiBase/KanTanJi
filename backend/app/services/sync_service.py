"""Applying what a device did while it was offline.

The device keeps an *outbox*: an ordered list of things the learner did —
finished a practice session, placed a lantern, changed the ground — each with an
id it generated itself. When it gets a connection it sends the list here. This
service replays each operation through the same services the online endpoints
use, so there is no second copy of the rules for bamboo, garden prices or
homework lateness.

Three properties make that safe:

* **Idempotent.** Every operation leaves a receipt keyed by its id. A device
  that never saw the response simply sends everything again, and each repeat is
  answered from its receipt instead of being applied twice.
* **Isolated.** Each operation runs in its own SAVEPOINT. One that cannot be
  applied (not enough bamboo, an item that is gone, homework that was deleted)
  is rolled back on its own and reported, while the rest of the batch stands.
* **Re-graded.** Practice arrives as raw answers, never as a score, and is
  graded again here against the deck. The device's own grading is only ever a
  preview.

A rejection is final: the receipt stores it, the device drops the operation and
tells the learner why. There is no "try again later" state, because nothing
about a rejected operation gets better with time.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db import models
from app.models.deck import Deck, VocabItem
from app.models.sync import (
    GardenClear,
    GardenGround,
    GardenPlace,
    GardenRemove,
    GardenUpdate,
    OperationResult,
    PracticeFinished,
    SyncOperation,
)
from app.models.user import User
from app.repositories.sync_repository import SyncRepository
from app.services.answer_matching import (
    grade_typed,
    grade_word_reading,
    reading_answers,
    word_readings,
)
from app.services.assessment_service import AssessmentError, AssessmentService
from app.services.deck_catalog import DeckCatalog
from app.services.garden_service import GardenError, GardenService
from app.services.generators import FULL_CREDIT
from app.services.practice_payout import session_payout
from app.services.generators.base import GeneratorContext, usable_vocab
from app.services.generators.imi_to_reading import accepted_forms, written_model, written_word_pool
from app.services.generators.imi_to_tango import meaning_to_word_pool
from app.services.kana import contains_kanji, is_typable_reading, normalise_reading
from app.services.stats_recorder import GradedAnswer, StatsRecorder

logger = logging.getLogger(__name__)

#: The exercises a device can play on its own. Tests are not among them: their
#: answer key never leaves the server.
OFFLINE_MODES = ("tango_to_imi", "tango_to_reading", "imi_to_tango", "imi_to_reading")

#: How far ahead of the server's clock a device may be and still be believed.
CLOCK_SKEW = timedelta(minutes=5)
#: Practice older than this is not accepted. Bounds how far back a device can
#: claim to have done something, which matters for homework lateness.
MAX_OFFLINE_AGE = timedelta(days=30)

_OPERATION = TypeAdapter(SyncOperation)


class Rejected(Exception):
    """An operation that will never be applied. The message is shown to the learner."""


class SyncService:
    def __init__(
        self,
        session: AsyncSession,
        receipts: SyncRepository,
        decks: DeckCatalog,
        garden: GardenService,
        assessments: AssessmentService,
        settings: Settings,
        stats: StatsRecorder | None = None,
    ) -> None:
        self._session = session
        self._stats = stats or StatsRecorder(session)
        self._receipts = receipts
        self._decks = decks
        self._garden = garden
        self._assessments = assessments
        self._settings = settings

    async def apply(self, user: User, operations: list[dict]) -> list[OperationResult]:
        """Apply each operation in the order the device recorded it."""
        user_id = uuid.UUID(user.id)
        return [await self._apply_one(user, user_id, raw) for raw in operations]

    async def _apply_one(self, user: User, user_id: uuid.UUID, raw: dict) -> OperationResult:
        try:
            operation = _OPERATION.validate_python(raw)
        except ValidationError:
            # Not readable, so not appliable — ever. Reported rather than raised
            # so it cannot block the rest of the queue. No receipt: without a
            # valid id there is nothing to key it by.
            return OperationResult(
                op_id=str(raw.get("op_id", "")) if isinstance(raw, dict) else "",
                kind=str(raw.get("kind", "")) if isinstance(raw, dict) else "",
                status="rejected",
                reason="This change could not be read, so it was dropped.",
            )

        receipt = await self._receipts.get(user_id, operation.op_id)
        if receipt is not None:
            stored = OperationResult.model_validate(receipt.result)
            return stored.model_copy(update={"replayed": True})

        try:
            # One savepoint per operation: a rejection undoes only itself.
            async with self._session.begin_nested():
                result = await self._dispatch(user, operation)
        except (Rejected, GardenError, AssessmentError) as exc:
            result = OperationResult(
                op_id=str(operation.op_id),
                kind=operation.kind,
                status="rejected",
                reason=str(exc),
            )

        await self._receipts.add(
            user_id=user_id,
            op_id=operation.op_id,
            kind=operation.kind,
            status=result.status,
            result=result.model_dump(mode="json"),
            client_created_at=operation.created_at,
        )
        return result

    async def _dispatch(self, user: User, operation) -> OperationResult:
        if isinstance(operation, PracticeFinished):
            return await self._practice(user, operation)

        if isinstance(operation, GardenPlace):
            await self._garden.place(
                user.id,
                plant_id=operation.plant_id,
                x=operation.x,
                y=operation.y,
                scale=operation.scale,
                client_id=operation.client_item_id,
                from_inventory=operation.from_inventory,
            )
        elif isinstance(operation, GardenUpdate):
            await self._garden.update_item(
                user.id,
                operation.item.key,
                x=operation.x,
                y=operation.y,
                scale=operation.scale,
                bring_to_front=operation.bring_to_front,
                send_to_back=operation.send_to_back and not operation.bring_to_front,
            )
        elif isinstance(operation, GardenRemove):
            await self._garden.remove_item(user.id, operation.item.key)
        elif isinstance(operation, GardenGround):
            await self._garden.set_ground(user.id, operation.ground)
        elif isinstance(operation, GardenClear):
            await self._garden.clear_all(user.id)

        return OperationResult(op_id=str(operation.op_id), kind=operation.kind, status="applied")

    # -- practice --------------------------------------------------------
    async def _practice(self, user: User, op: PracticeFinished) -> OperationResult:
        now = datetime.now(timezone.utc)
        completed_at = _as_utc(op.completed_at)
        if completed_at > now + CLOCK_SKEW:
            raise Rejected("This practice is dated in the future, so it was not counted.")
        if completed_at < now - MAX_OFFLINE_AGE:
            raise Rejected("This practice is more than 30 days old, so it was not counted.")
        # Never later than the moment it arrived, whatever the device's clock says.
        completed_at = min(completed_at, now)

        if op.mode not in OFFLINE_MODES:
            raise Rejected("That exercise cannot be played offline.")

        deck = await self._decks.resolve(op.deck_id, user.id)
        if deck is None:
            raise Rejected("The deck this practice used is no longer available.")

        ids = [answer.vocab_id for answer in op.answers]
        if len(set(ids)) != len(ids):
            raise Rejected("This practice asked the same word twice, so it was not counted.")
        if len(ids) > self._settings.max_question_count:
            raise Rejected("This practice had more questions than allowed.")

        pool = _eligible(deck, op.mode, op.lesson_keys, op.max_level, op.meaning_language, op.labels)
        graded: list[GradedAnswer] = []
        for answer in op.answers:
            item = pool.get(answer.vocab_id)
            if item is None:
                # Either it was never in this deck, or the deck has changed since.
                # Both mean the session can no longer be checked honestly.
                raise Rejected("The deck has changed since this practice, so it was not counted.")
            credit, compared_with = _grade(
                item,
                op.mode,
                answer.chosen_meaning,
                answer.text,
                op.meaning_language,
                chosen_word=answer.chosen_word,
                pool=list(pool.values()),
                vocab=deck.vocab,
                require_kanji=op.require_kanji,
            )
            graded.append(GradedAnswer(answer, item, credit, compared_with))
        credits = [entry.credit for entry in graded]

        score = float(sum(credits))
        max_score = float(len(credits))

        # Homework is checked before anything is paid, so a refusal costs nothing.
        assignment = None
        if op.assignment_id:
            assignment = await self._homework_for(user, op, deck, len(pool), completed_at)

        # Paid answer by answer in the order given, as the device showed it:
        # right answers in a row multiply, mistakes cost (`practice_payout`).
        # Mistakes cost only what the session earned: a bad one pays 0.
        awarded = session_payout(credits, self._garden.payout_rules()).net
        await self._garden.apply_bamboo(user.id, awarded)
        await self._garden.record_practice(user.id, at=completed_at)
        # The streak counts the learner's own day: the device says how far
        # from UTC it was, and an older client that does not say gets UTC.
        offset = timedelta(minutes=op.utc_offset_minutes or 0)
        streak = await self._garden.record_streak(
            user.id, day=(completed_at + offset).date(), score=score, max_score=max_score
        )
        # The chest every practice that counts gives, waiting to be opened.
        chest = await self._garden.award_practice_chest(user.id, score=score, max_score=max_score)

        submission = None
        if assignment is not None:
            submission = await self._assessments.record_attempt(
                assignment, user, score=score, max_score=max_score, completed_at=completed_at
            )

        # Every answer, for the statistics. Inside this operation's savepoint:
        # a rejected operation records nothing, and a replay never gets here.
        await self._stats.practice(
            user_id=uuid.UUID(user.id),
            attempt_id=op.op_id,
            deck=deck,
            mode=op.mode,
            language=op.meaning_language,
            graded=graded,
            answered_at=completed_at,
            assignment_id=assignment.id if assignment is not None else None,
        )

        return OperationResult(
            op_id=str(op.op_id),
            kind=op.kind,
            status="applied",
            bamboo_awarded=awarded,
            score=score,
            max_score=max_score,
            submission=submission,
            streak=streak,
            chest_awarded=chest,
        )

    async def _homework_for(
        self,
        user: User,
        op: PracticeFinished,
        deck: Deck,
        pool_size: int,
        completed_at: datetime,
    ) -> models.Assignment:
        try:
            assignment = await self._assessments.assignment_for_attempt(op.assignment_id, user)
        except AssessmentError as exc:
            raise Rejected("That homework no longer exists, so the attempt was not filed.") from exc

        if assignment.kind.value != "deck_practice":
            raise Rejected("This homework needs a connection.")
        if assignment.deck_id != deck.db_id or (assignment.mode or "tango_to_imi") != op.mode:
            raise Rejected("This homework has changed since it was done, so it was not filed.")
        # The lessons and level the teacher set, not a friendlier choice of the
        # student's. Compared as sets: the order the device lists them in is
        # not part of the homework.
        if set(assignment.lesson_keys or []) != set(op.lesson_keys or []) or (
            assignment.max_level != op.max_level
        ):
            raise Rejected("This attempt practised different lessons than the homework set.")
        if set(assignment.labels or []) != set(op.labels or []):
            raise Rejected("This attempt practised different tags than the homework set.")
        # How many words there are to ask depends on the language, so only one the
        # teacher allows counts: a sparsely translated one would be a short paper.
        # Homework from before there was a choice allows any its deck has.
        allowed = assignment.meaning_languages or deck.languages
        used = op.meaning_language or self._settings.library_primary_language
        if allowed and used not in allowed:
            raise Rejected("This homework does not allow meanings in that language, so it was not filed.")
        if completed_at < _as_utc(assignment.created_at):
            raise Rejected("This attempt is dated before the homework was set.")

        # A homework attempt must be the whole paper. Otherwise leaving out the
        # questions you got wrong would raise your pass rate.
        expected = min(
            assignment.question_count or self._settings.default_question_count,
            self._settings.max_question_count,
            pool_size,
        )
        if len(op.answers) != expected:
            raise Rejected("This homework attempt is incomplete, so it was not filed.")
        return assignment


def _eligible(
    deck: Deck,
    mode: str,
    lesson_keys: list[str] | None = None,
    max_level: int | None = None,
    language: str | None = None,
    labels: list[str] | None = None,
) -> dict[str, VocabItem]:
    """The words this exercise could have asked — the generators' own rule."""
    context = GeneratorContext(
        question_count=0,
        choice_count=0,
        lesson_keys=lesson_keys,
        max_level=max_level,
        language=language,
        labels=labels,
    )
    if mode == "imi_to_tango":
        return {item.id: item for item in meaning_to_word_pool(deck, context)}
    if mode == "imi_to_reading":
        return {item.id: item for item in written_word_pool(deck, context)}
    pool = usable_vocab(deck, context)
    if mode == "tango_to_reading":
        pool = [
            item
            for item in pool
            if contains_kanji(item.surface) and is_typable_reading(item.reading)
        ]
    return {item.id: item for item in pool}


def _grade(
    item: VocabItem,
    mode: str,
    chosen: str | None,
    typed: str | None,
    language: str | None = None,
    *,
    chosen_word: str | None = None,
    pool: list[VocabItem] | None = None,
    vocab: list[VocabItem] | None = None,
    require_kanji: bool = False,
) -> tuple[float, str | None]:
    """The credit for one answer, and the form a typed answer was compared
    with (``None`` for a choice) — which the statistics need to tell what kind
    of mistake it was.

    ``pool`` is what the exercise could ask, ``vocab`` the whole deck: word →
    reading accepts the reading of any entry written the same. ``require_kanji``
    is meaning → word, written, with a word's kanji asked for."""
    # A reading with an optional part, (お)みず, is right with it and without;
    # the full form is the model.
    model, _ = reading_answers(item.reading)
    if mode == "imi_to_reading":
        # The word written in kana: its reading, its kanji, or a word meaning
        # the same — the forms the generator accepted (``accepted_forms``). With
        # kanji asked for, a word that has them counts only written with them.
        model = written_model(item, require_kanji=require_kanji)
        if not normalise_reading(typed or ""):
            return 0.0, model
        grade = grade_typed(
            typed or "",
            model,
            accepted=accepted_forms(
                item,
                pool or [item],
                lambda word: word.meaning_in(language),
                require_kanji=require_kanji,
            ),
        )
        # With kanji asked for, an answer with none is not "one character off"
        # (め for 目): unless it is an accepted form outright, it earns nothing,
        # compared with the word as written (as the device shows it).
        if (
            require_kanji
            and contains_kanji(item.surface)
            and grade.credit < FULL_CREDIT
            and not contains_kanji(typed or "")
        ):
            return 0.0, model
        return grade.credit, grade.compared_with
    if mode == "imi_to_tango":
        # The options were words; the right one is written the same as the word
        # asked for. By surface, not by row: the same word listed under another
        # of its kanji is just as right.
        return (FULL_CREDIT if chosen_word and chosen_word.strip() == item.surface else 0.0), None
    if mode == "tango_to_imi":
        # The options were meanings, in the language the learner chose; one is
        # right exactly when it means the same as the word. Compared the way
        # the generator keeps them distinct.
        expected = item.meaning_in(language)
        return (FULL_CREDIT if chosen and _meaning(chosen) == _meaning(expected) else 0.0), None

    if not normalise_reading(typed or ""):
        return 0.0, model
    # Word → reading: only the word was shown, so the reading of another entry
    # written the same (十分: じゅっぷん, じゅうぶん) is right too.
    readings = word_readings(item, vocab or [item], lambda word: word.meaning_in(language))
    grade = grade_word_reading(typed or "", readings)
    return grade.credit, grade.compared_with


def _meaning(value: str) -> str:
    return " ".join(value.lower().split())


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value

