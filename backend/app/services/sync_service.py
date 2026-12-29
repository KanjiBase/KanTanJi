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
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db import models
from app.exercises.base import Exercise, GeneratorContext, GradeScope
from app.exercises.evidence import weigh
from app.exercises.items import Item, ItemRef, names, ref_of
from app.exercises.registry import get_exercise
from app.models.deck import Deck
from app.models.sync import (
    FavouriteSet,
    GardenClear,
    GardenGround,
    GardenPlace,
    GardenRemove,
    GardenUpdate,
    OperationResult,
    PracticeAnswer,
    PracticeFinished,
    PreferenceSet,
    StepMarked,
    SyncOperation,
    WordAdd,
)
from app.models.user import User
from app.repositories.sync_repository import SyncRepository
from app.steps.exercise import ExerciseSettings
from app.services.assessment_service import AssessmentError, AssessmentService
from app.services.deck_catalog import DeckCatalog, DeckCatalogError
from app.services.favourite_service import FavouriteError, FavouriteService
from app.services.game_service import after_hint
from app.services.garden_service import GardenError, GardenService
from app.services.preference_service import PreferenceError, PreferenceService
from app.services.practice_payout import session_payout
from app.services.stats_recorder import GradedAnswer, StatsRecorder
from app.services.step_marks import StepMarkError, StepMarks
from app.services.word_service import WordError, WordService

logger = logging.getLogger(__name__)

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
        preferences: PreferenceService,
        favourites: FavouriteService,
        words: WordService,
        settings: Settings,
        marks: StepMarks,
        stats: StatsRecorder | None = None,
    ) -> None:
        self._session = session
        self._stats = stats or StatsRecorder(session)
        self._receipts = receipts
        self._decks = decks
        self._garden = garden
        self._assessments = assessments
        self._preferences = preferences
        self._favourites = favourites
        self._words = words
        self._settings = settings
        self._marks = marks

    async def apply(self, user: User, operations: list[dict]) -> list[OperationResult]:
        """Apply each operation in the order the device recorded it."""
        user_id = uuid.UUID(user.id)
        # Locked for the whole request, outside the operations' savepoints: a
        # rejected operation rolls its savepoint back, and a lock taken inside
        # it would go with it while the garden stayed loaded.
        await self._garden.lock(user.id)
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
        except (
            Rejected, GardenError, AssessmentError, PreferenceError, FavouriteError, StepMarkError,
            DeckCatalogError, WordError,
        ) as exc:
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
        elif isinstance(operation, PreferenceSet):
            await self._preferences.set(
                user, operation.key, operation.value, changed_at=_as_utc(operation.changed_at)
            )
        elif isinstance(operation, FavouriteSet):
            await self._favourites.set(
                user, operation.item, operation.starred, changed_at=_as_utc(operation.changed_at)
            )
        elif isinstance(operation, WordAdd):
            await self._words.add(user, operation)
        elif isinstance(operation, StepMarked):
            now = datetime.now(timezone.utc)
            at = min(_as_utc(operation.created_at or now), now)
            await self._marks.set(user, operation.step_id, done=operation.done, at=at)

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

        graded = await self._grade(user, op)
        # The streak counts the learner's own day: the device says how far
        # from UTC it was, and an older client that does not say gets UTC.
        day = (completed_at + timedelta(minutes=op.utc_offset_minutes or 0)).date()
        if op.game:
            return await self._game(user, op, graded, completed_at, day)
        if graded[0].exercise.self_graded:
            return await self._cards(user, op, graded, completed_at, day)
        credits = [entry.grade.credit for entry in graded]

        score = float(sum(credits))
        max_score = float(len(credits))

        # Homework is checked before anything is paid, so a refusal costs nothing.
        assignment = part = None
        if op.assignment_id:
            assignment, part = await self._homework_for(user, op, graded, completed_at)

        # Paid answer by answer in the order given, as the device showed it:
        # right answers in a row multiply, mistakes cost (`practice_payout`).
        # Mistakes cost only what the session earned: a bad one pays 0.
        awarded = session_payout(credits, self._garden.payout_rules()).net
        await self._garden.apply_bamboo(user.id, awarded)
        await self._garden.record_practice(user.id, at=completed_at)
        streak = await self._garden.record_streak(
            user.id, day=day, score=score, max_score=max_score
        )
        # The chest every practice that counts gives, waiting to be opened.
        chest = await self._garden.award_practice_chest(user.id, score=score, max_score=max_score)

        submission = None
        if assignment is not None:
            submission = await self._assessments.record_attempt(
                assignment, part, user, score=score, max_score=max_score, completed_at=completed_at
            )

        # Every answer, for the statistics. Inside this operation's savepoint:
        # a rejected operation records nothing, and a replay never gets here.
        await self._stats.practice(
            user_id=uuid.UUID(user.id),
            attempt_id=op.op_id,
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

    async def _cards(
        self, user: User, op: PracticeFinished, graded: list[GradedAnswer], completed_at: datetime, day: date
    ) -> OperationResult:
        """Flash cards: what counts is having looked at them, never the ratings,
        so there is nothing to gain by claiming to have known one."""
        if op.assignment_id:
            raise Rejected("Flash cards cannot be handed in as homework.")
        outcome = await self._garden.record_cards(user.id, day=day, count=len(graded))
        await self._garden.apply_bamboo(user.id, outcome.awarded)
        await self._garden.record_practice(user.id, at=completed_at)
        await self._stats.practice(
            user_id=uuid.UUID(user.id), attempt_id=op.op_id, graded=graded, answered_at=completed_at,
            assignment_id=None,
        )
        return OperationResult(
            op_id=str(op.op_id), kind=op.kind, status="applied", bamboo_awarded=outcome.awarded,
            streak=outcome.streak, chest_awarded=outcome.chest,
        )

    async def _game(
        self, user: User, op: PracticeFinished, graded: list[GradedAnswer], completed_at: datetime, day: date
    ) -> OperationResult:
        """A game played on the device: each answer counts for what the form it
        was asked in proves, and it is paid within the day's game bamboo, as on
        the external API (``GameService``)."""
        if op.assignment_id:
            raise Rejected("A game cannot be handed in as homework.")
        weighed: list[GradedAnswer] = []
        answers: list[tuple[float, bool]] = []
        for entry in graded:
            exercise, options = entry.exercise, entry.answer.options
            if exercise.self_graded:
                raise Rejected("Games are not played with flash cards yet, so this was not counted.")
            if exercise.answer_type == "choice":
                # No more options than the deck has words to offer.
                if options is None or options > len(entry.scope.pool):
                    raise Rejected("A game's choice must say how many options it offered.")
                evidence = weigh("choice", entry.grade.credit, options)
            else:
                if options is not None:
                    raise Rejected("A typed answer has no options.")
                evidence = weigh("typed", entry.grade.credit)
            counts = after_hint(evidence.counts) if entry.answer.hinted else evidence.counts
            answers.append((counts, evidence.self_graded))
            weighed.append(
                replace(
                    entry,
                    grade=replace(entry.grade, credit=counts),
                    moves_schedule=evidence.schedules,
                )
            )
        # Counted on the day it arrives, in UTC, as on the external API: a
        # device could otherwise date a game onto another day (its offset, or
        # a day in the past) whose game bamboo is still unspent.
        paid, _ = await self._garden.pay_game(user.id, answers, day=datetime.now(timezone.utc).date())
        await self._garden.record_practice(user.id, at=completed_at)
        await self._stats.practice(
            user_id=uuid.UUID(user.id), attempt_id=op.op_id, graded=weighed, answered_at=completed_at,
            assignment_id=None, app=op.game,
        )
        return OperationResult(
            op_id=str(op.op_id), kind=op.kind, status="applied", bamboo_awarded=paid,
            score=float(sum(counts for counts, _ in answers)), max_score=float(len(answers)),
        )

    async def _grade(self, user: User, op: PracticeFinished) -> list[GradedAnswer]:
        """Every answer graded against its own deck and exercise, in the order given."""
        modes = {answer.mode: get_exercise(answer.mode or "") for answer in op.answers}
        if any(exercise is None or not exercise.offline for exercise in modes.values()):
            raise Rejected("That exercise cannot be played offline.")
        if any((answer.rating is not None) != modes[answer.mode].self_graded for answer in op.answers):
            raise Rejected("Only a flash card is rated, and it has to be, so this was not counted.")
        if len({exercise.self_graded for exercise in modes.values()}) > 1:
            raise Rejected("This practice mixed flash cards with other exercises, so it was not counted.")

        decks: dict[str, tuple[Deck, GeneratorContext]] = {}
        for part in op.decks:
            deck = await self._decks.resolve(part.deck_id, user.id)
            if deck is None:
                raise Rejected("The deck this practice used is no longer available.")
            if any(deck.db_id == other.db_id for other, _ in decks.values()):
                raise Rejected("This practice listed the same deck twice, so it was not counted.")
            decks[part.deck_id] = deck, GeneratorContext(
                words=part,
                language=op.meaning_language,
                options=op.options,
            )

        scopes: dict[tuple[str, str], GradeScope] = {}
        rows: set[tuple[str, str]] = set()
        items: dict[tuple[str, ItemRef], str] = {}
        graded: list[GradedAnswer] = []
        for answer in op.answers:
            deck_id, mode, exercise = answer.deck_id, answer.mode, modes[answer.mode]
            if deck_id not in decks:
                raise Rejected("This practice used a deck it did not list, so it was not counted.")
            if (deck_id, mode) not in scopes:
                deck, context = decks[deck_id]
                scopes[deck_id, mode] = GradeScope(deck, exercise.pool(deck, context), context)
            scope = scopes[deck_id, mode]
            item = _asked(answer, exercise, scope)
            # Once per exercise: by its row, and whatever the deck by its item.
            # Not in a game, where a missed word comes back on purpose; what a
            # game pays is bounded by the day's game bamboo instead.
            repeated = (mode, item.id) in rows or items.setdefault((mode, ref_of(item)), deck_id) != deck_id
            if repeated and not op.game:
                raise Rejected("This practice asked the same word twice, so it was not counted.")
            rows.add((mode, item.id))
            graded.append(
                GradedAnswer(answer, item, exercise.grade(item, answer, scope), exercise, scope)
            )
        return graded

    async def _homework_for(
        self,
        user: User,
        op: PracticeFinished,
        graded: list[GradedAnswer],
        completed_at: datetime,
    ) -> tuple[models.Assignment, models.Step]:
        """The homework, and the part of it this is an attempt at."""
        try:
            assignment, step = await self._assessments.assignment_for_attempt(op.assignment_id, user, op.step_id)
        except AssessmentError as exc:
            raise Rejected(f"The attempt was not filed: {exc}") from exc

        if step.deck_id is None:
            raise Rejected("This homework needs a connection.")
        homework = ExerciseSettings.model_validate(step.settings)
        if len(op.decks) > 1 or len({entry.exercise.key for entry in graded}) > 1:
            raise Rejected("Homework is one deck and one exercise, so this was not filed.")
        [part], exercise, scope = op.decks, graded[0].exercise, graded[0].scope
        deck = scope.deck
        if step.deck_id != deck.db_id or homework.mode != exercise.key:
            raise Rejected("This homework has changed since it was done, so it was not filed.")
        # The words the teacher set, not a friendlier choice of the student's.
        if not homework.same_as(part):
            raise Rejected("This attempt practised other words than the homework set.")
        # Nor an easier form of the exercise.
        if {key for key, on in op.options.items() if on} != {key for key, on in homework.options.items() if on}:
            raise Rejected("This attempt was done with other settings than the homework set.")
        # How many words there are to ask depends on the language, so only one the
        # teacher allows counts: a sparsely translated one would be a short paper.
        # Homework from before there was a choice allows any its deck has.
        allowed = homework.meaning_languages or deck.languages
        used = op.meaning_language or self._settings.library_primary_language
        if allowed and used not in allowed:
            raise Rejected("This homework does not allow meanings in that language, so it was not filed.")
        if completed_at < _as_utc(assignment.created_at):
            raise Rejected("This attempt is dated before the homework was set.")

        # A homework attempt must be the whole paper. Otherwise leaving out the
        # questions you got wrong would raise your pass rate.
        expected = min(
            homework.question_count or self._settings.default_question_count,
            self._settings.max_question_count,
            len(scope.pool),
        )
        if len(op.answers) != expected:
            raise Rejected("This homework attempt is incomplete, so it was not filed.")
        return assignment, step


def _asked(answer: PracticeAnswer, exercise: Exercise, scope: GradeScope) -> Item:
    """The word or kanji an answer is about, among those its exercise could have asked."""
    ref = None
    if answer.item is not None:
        try:
            ref = ItemRef.parse(answer.item)
        except ValueError as exc:
            raise Rejected("This practice asked something unknown, so it was not counted.") from exc
        if ref.type not in exercise.item_types:
            raise Rejected("That exercise does not ask this kind of thing, so it was not counted.")
    for word in scope.pool:
        if answer.vocab_id is not None and word.id != answer.vocab_id:
            continue
        if ref is None or names(ref, word):
            return word
    # Either it was never in this deck, or the deck has changed since. Both
    # mean the session can no longer be checked honestly.
    raise Rejected("The deck has changed since this practice, so it was not counted.")


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

