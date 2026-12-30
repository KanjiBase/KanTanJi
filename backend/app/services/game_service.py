"""Games on the external API: a session of items, questions about them one at
a time, answers graded here, and one payout when it is finished.

The game decides nothing that counts. It says what it wants to ask (an item,
a skill, a form) and what the player did; the server makes the question out
of the exercise that asks that skill in that form, keeps the key, grades the
answer, and weighs it by the form it was asked in (``app.exercises.evidence``):
a pick between two proves little, so it pays flat and leaves the schedule
alone. Finishing pays like practice does (``practice_payout``), up to
``game_bamboo_per_day`` for all games together, and records every answer for
the statistics and the schedule with ``source = "game"``.
"""

from __future__ import annotations

import random
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone


from app.core.config import Settings
from app.exercises.base import PARTIAL_CREDIT, Exercise, Grade, GeneratorContext, GradeScope, lesson_lookup
from app.exercises.evidence import weigh
from app.exercises.items import ref_of
from app.exercises.registry import available_exercises, get_exercise
from app.models.deck import Deck, VocabItem
from app.models.game import MAX_DECKS, DealtItem, GameState, GivenAnswer, IssuedQuestion, ItemTraits, OptionKey
from app.models.schedule import ItemState
from app.models.selection import WordSelection
from app.models.sync import PracticeAnswer
from app.models.user import User
from app.repositories.game_session_repository import GameSessionRepository, StoredSession
from app.schemas.game import (
    AnswerRequest,
    AnswerResult,
    Amount,
    GameQuestion,
    Hint,
    ItemProgress,
    QuestionRequest,
    SessionFinished,
    SessionItem,
    SessionStart,
    SessionStarted,
    Solution,
)
from app.schemas.quiz import QuestionPublic
from app.services.deck_catalog import DeckCatalog
from app.services.garden_service import GardenService
from app.services.game_traits import course_levels, family_ids, kanji_of, kind_of
from app.services.practice_queue import Candidate, Standing, deal, standing_of
from app.services.schedule_service import ScheduleService
from app.services.stats_recorder import GradedAnswer, StatsRecorder

BAMBOO = "bamboo"
#: The most a right answer counts for on an item whose word was shown first.
HINTED_COUNTS = PARTIAL_CREDIT
#: Open sessions one account may have; it bounds what one account can store.
MAX_OPEN_SESSIONS = 10
#: Sessions one account may start in a day: kept a week, they bound what it can store.
MAX_SESSIONS_A_DAY = 200
#: Questions a session may ask, per item dealt: a missed one comes back a few times.
QUESTIONS_PER_ITEM = 6
#: Finished or expired sessions are kept this long, then dropped.
KEEP_ENDED = timedelta(days=7)
_FORM_ANSWER = {"choice": "choice", "typed": "text"}


class GameError(Exception):
    """A request that cannot be done; ``status`` is the HTTP status it means."""

    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


def after_hint(counts: float) -> float:
    """What a right answer counts for once the player has just seen the word."""
    return min(counts, HINTED_COUNTS)


def decks_to_deal(listed: Sequence[str], last_practised: dict[str, datetime]) -> list[str]:
    """The decks a session that names none is dealt from: those practised
    most recently first (by any answer recorded in them, ``answer_events``),
    then the rest in the order ``GET /decks`` lists them; ``MAX_DECKS`` at most.
    The sort is stable, so equal times keep the listed order too."""
    practised = sorted((deck for deck in listed if deck in last_practised), key=last_practised.__getitem__, reverse=True)
    return [*practised, *(deck for deck in listed if deck not in last_practised)][:MAX_DECKS]


def exercise_for(skill: str, form: str) -> Exercise | None:
    """The exercise that asks this skill in this form, as each declares."""
    return next(
        (
            exercise
            for exercise in available_exercises()
            if exercise.skill == skill
            and exercise.answer_type == _FORM_ANSWER[form]
            and not exercise.self_graded
            and "word" in exercise.item_types
        ),
        None,
    )


class GameService:
    def __init__(
        self,
        sessions: GameSessionRepository,
        catalog: DeckCatalog,
        schedules: ScheduleService,
        garden: GardenService,
        stats: StatsRecorder,
        settings: Settings,
    ) -> None:
        self._sessions = sessions
        self._catalog = catalog
        self._schedules = schedules
        self._garden = garden
        self._stats = stats
        self._settings = settings

    # -- the account ---------------------------------------------------------
    async def balances(self, user: User) -> list[Amount]:
        return [Amount(currency=BAMBOO, amount=await self._garden.balance(user.id))]

    # -- a session -------------------------------------------------------------
    async def start(
        self, user: User, request: SessionStart, *, app: str, token_id: str | None, now: datetime | None = None
    ) -> SessionStarted:
        now = now or datetime.now(timezone.utc)
        await self._sessions.lock_owner(user.id)
        await self._sessions.delete_ended_before(user.id, now - KEEP_ENDED)
        if await self._sessions.count_open(user.id, now) >= MAX_OPEN_SESSIONS:
            raise GameError("Too many game sessions are open. Finish one first.", 429)
        if await self._sessions.count_started_since(user.id, now - timedelta(days=1)) >= MAX_SESSIONS_A_DAY:
            raise GameError("That is enough game sessions for today.", 429)
        exercises = [
            exercise
            for skill in dict.fromkeys(request.skills)
            for form in dict.fromkeys(request.forms)
            if (exercise := exercise_for(skill, form)) is not None
        ]
        if not exercises:
            raise GameError("No exercise asks that skill in that form.")

        selection = WordSelection(lesson_keys=request.lesson_keys)
        context = GeneratorContext(words=selection, language=request.language)
        candidates: list[Candidate] = []
        where: dict[str, tuple[str, VocabItem, int]] = {}
        deck_ids = request.deck_ids if request.deck_ids is not None else await self._recent_decks(user)
        for deck_id in dict.fromkeys(deck_ids):
            deck = await self._catalog.resolve(deck_id, user.id)
            if deck is None:
                raise GameError("There is no such deck.", 404)
            level = course_levels(deck)
            for item, order in _askable(deck, exercises, context):
                ref = str(ref_of(item))
                if ref in where:
                    continue
                where[ref] = deck.id, item, level(item)
                candidates.append(Candidate(ref, order))
        if not candidates:
            raise GameError("These decks have nothing to ask that way.")

        states = (await self._schedules.of(uuid.UUID(user.id))).states
        dealt = deal(
            candidates, states, skills=request.skills, size=request.size, now=now,
            mix=request.mix,
        )
        families = family_ids(char for one in dealt for char in kanji_of(where[one.item][1]))

        def dealt_item(item: str, standing: Standing) -> DealtItem:
            deck_id, word, level = where[item]
            traits = ItemTraits(
                kind=kind_of(word), level=level, families=[families[char] for char in kanji_of(word)]
            )
            return DealtItem(item=item, standing=standing, deck_id=deck_id, vocab_id=word.id, traits=traits)

        state = GameState(
            language=request.language,
            skills=list(dict.fromkeys(request.skills)),
            forms=list(dict.fromkeys(request.forms)),
            mix=request.mix,
            lesson_keys=request.lesson_keys,
            items=[dealt_item(one.item, one.standing) for one in dealt],
        )
        stored = await self._sessions.add(
            user.id, token_id=token_id, app=app,
            expires_at=now + timedelta(minutes=self._settings.game_session_minutes), state=state,
        )
        return SessionStarted(
            session_id=stored.id,
            expires_at=stored.expires_at,
            items=[SessionItem(item=one.item, standing=one.standing, traits=one.traits) for one in state.items],
        )

    async def _recent_decks(self, user: User) -> list[str]:
        listed = await self._catalog.list_for(user.id)
        practised = await self._sessions.last_practised(user.id, [deck.db_id for deck in listed])
        return decks_to_deal(
            [deck.id for deck in listed], {deck.id: practised[deck.db_id] for deck in listed if deck.db_id in practised}
        )

    async def hint(self, user: User, session_id: str, item: str, *, now: datetime | None = None) -> Hint:
        """The word of a new item, shown before it is asked; a right answer on
        it in this session then counts at most ``HINTED_COUNTS``."""
        stored = await self._open(user, session_id, now)
        state = stored.state
        dealt = next((one for one in state.items if one.item == item), None)
        if dealt is None:
            raise GameError("That item is not in this session.")
        if dealt.standing != "new":
            raise GameError("Only a new word can be shown before it is asked.")
        deck, _ = await self._deck(user, dealt.deck_id, state)
        word = _word(deck, dealt.vocab_id)
        if item not in state.hints:
            state.hints.append(item)
            await self._sessions.save_state(stored.id, state)
        return Hint(item=item, surface=word.surface, reading=word.reading, meaning=word.meaning_in(state.language))

    async def ask(
        self, user: User, session_id: str, request: QuestionRequest, *, now: datetime | None = None
    ) -> GameQuestion:
        stored = await self._open(user, session_id, now)
        state = stored.state
        if request.skill not in state.skills or request.form not in state.forms:
            raise GameError("This session was not started for that skill or form.")
        dealt = next((one for one in state.items if one.item == request.item), None)
        if dealt is None:
            raise GameError("That item is not in this session.")
        if len(state.questions) >= QUESTIONS_PER_ITEM * len(state.items):
            raise GameError("This session has asked all it may. Finish it and start another.", 429)
        exercise = exercise_for(request.skill, request.form)
        if exercise is None:
            raise GameError("No exercise asks that skill in that form.")

        deck, context = await self._deck(user, dealt.deck_id, state)
        context.question_count, context.choice_count = 1, request.options
        context.rng, context.prompts = random.Random(), [dealt.vocab_id]
        generated = exercise.generate(deck, context)
        if not generated:
            raise GameError("That item cannot be asked that way.")
        [question] = generated
        state.questions.append(
            IssuedQuestion(
                id=question.id, item=dealt.item, deck_id=dealt.deck_id, vocab_id=dealt.vocab_id,
                exercise=exercise.key, form=request.form,
                options=[OptionKey(id=option.id, text=option.text) for option in question.options],
                correct_option_id=question.correct_option_id,
            )
        )
        await self._sessions.save_state(stored.id, state)
        public = QuestionPublic.from_question(question, len(state.questions) - 1)
        return GameQuestion(
            question_id=question.id, item=dealt.item, skill=request.skill, form=request.form,
            prompt=public.prompt, options=public.options, typed_input=public.typed_input,
        )

    async def answer(
        self, user: User, session_id: str, request: AnswerRequest, *, now: datetime | None = None
    ) -> AnswerResult:
        stored = await self._open(user, session_id, now)
        state = stored.state
        question = next((one for one in state.questions if one.id == request.question_id), None)
        if question is None:
            raise GameError("There is no such question in this session.", 404)
        deck, context = await self._deck(user, question.deck_id, state)
        exercise = _exercise(question.exercise)
        item = _word(deck, question.vocab_id)
        # One answer per question: a repeat, whatever it says, gets the first one's result.
        if question.answer is None:
            raw = self._raw(question, exercise, request)
            scope = GradeScope(deck, exercise.pool(deck, context), context)
            grade = exercise.grade(item, raw, scope)
            evidence = weigh(question.form, grade.credit, len(question.options))
            counts = after_hint(evidence.counts) if question.item in state.hints else evidence.counts
            question.answer = GivenAnswer(
                option_id=request.option_id, text=raw.text if question.form == "typed" else None,
                credit=grade.credit, counts=counts, moves_schedule=evidence.schedules,
                flat=evidence.self_graded, compared_with=grade.compared_with, ms=request.ms,
            )
            await self._sessions.save_state(stored.id, state)
        given = question.answer
        return AnswerResult(
            question_id=question.id, credit=given.credit, counts=given.counts,
            moves_schedule=given.moves_schedule,
            solution=Solution(
                surface=item.surface, reading=item.reading, meaning=item.meaning_in(state.language),
                correct_option_id=question.correct_option_id,
            ),
        )

    async def finish(self, user: User, session_id: str, *, now: datetime | None = None) -> SessionFinished:
        now = now or datetime.now(timezone.utc)
        stored = await self._sessions.get(user.id, session_id, lock=True)
        if stored is None:
            raise GameError("There is no such session.", 404)
        if stored.result is not None:
            return SessionFinished.model_validate(stored.result)
        if stored.expires_at <= now:
            raise GameError("This session has expired, so it cannot be finished.", 410)
        state = stored.state
        answered = [question for question in state.questions if question.answer is not None]

        graded: list[GradedAnswer] = []
        decks: dict[str, tuple[Deck, GeneratorContext]] = {}
        for question in answered:
            if question.deck_id not in decks:
                decks[question.deck_id] = await self._deck(user, question.deck_id, state)
            deck, context = decks[question.deck_id]
            exercise, given = _exercise(question.exercise), question.answer
            assert given is not None
            graded.append(
                GradedAnswer(
                    answer=self._raw(question, exercise, AnswerRequest(
                        question_id=question.id, option_id=given.option_id, text=given.text,
                    )),
                    item=_word(deck, question.vocab_id),
                    # What it counts for, so the schedule and the statistics agree with the pay.
                    grade=Grade(given.counts, given.compared_with),
                    exercise=exercise,
                    scope=GradeScope(deck, exercise.pool(deck, context), context),
                    moves_schedule=given.moves_schedule,
                )
            )

        # The UTC day, not the player's: an offset the caller chooses could
        # spread one day's game bamboo over two.
        day = now.date()
        paid, capped = await self._garden.pay_game(
            user.id, [(q.answer.counts, q.answer.flat) for q in answered if q.answer is not None], day=day
        )
        if graded:
            await self._garden.record_practice(user.id, at=now)
            await self._stats.practice(
                user_id=uuid.UUID(user.id), attempt_id=uuid.UUID(stored.id), graded=graded, answered_at=now,
                assignment_id=None, app=stored.app,
            )

        result = SessionFinished(
            rewards=[Amount(currency=BAMBOO, amount=paid)],
            balances=await self.balances(user),
            capped=capped,
            progress=await self._progress(user, graded, now),
        )
        await self._sessions.finish(stored.id, now, result.model_dump(mode="json"))
        return result

    # -- helpers -----------------------------------------------------------------
    async def _open(self, user: User, session_id: str, now: datetime | None) -> StoredSession:
        now = now or datetime.now(timezone.utc)
        stored = await self._sessions.get(user.id, session_id, lock=True)
        if stored is None:
            raise GameError("There is no such session.", 404)
        if stored.finished_at is not None:
            raise GameError("This session is finished.", 409)
        if stored.expires_at <= now:
            raise GameError("This session has expired.", 410)
        return stored

    async def _deck(self, user: User, deck_id: str, state: GameState) -> tuple[Deck, GeneratorContext]:
        deck = await self._catalog.resolve(deck_id, user.id)
        if deck is None:
            raise GameError("A deck of this session is no longer available.", 409)
        return deck, GeneratorContext(words=WordSelection(lesson_keys=state.lesson_keys), language=state.language)

    @staticmethod
    def _raw(question: IssuedQuestion, exercise: Exercise, request: AnswerRequest) -> PracticeAnswer:
        """The answer as a device would send it, so it is graded the same way."""
        fields: dict[str, str] = {}
        if question.form == "choice":
            option = next((one for one in question.options if one.id == request.option_id), None)
            if option is None:
                raise GameError("Pick one of the question's options.")
            assert exercise.choice_field is not None
            fields[exercise.choice_field] = option.text
        else:
            fields["text"] = (request.text or "").strip()
        return PracticeAnswer(
            vocab_id=question.vocab_id, item=question.item, deck_id=question.deck_id, mode=exercise.key, **fields
        )

    async def _progress(self, user: User, graded: Sequence[GradedAnswer], now: datetime) -> list[ItemProgress]:
        asked = list(dict.fromkeys((str(ref_of(entry.item)), entry.exercise.skill) for entry in graded))
        if not asked:
            return []
        states: dict[tuple[str, str], ItemState] = {
            (state.item, state.skill): state for state in (await self._schedules.of(uuid.UUID(user.id))).states
        }
        return [
            ItemProgress(
                item=item, skill=skill,
                standing=standing_of([states[item, skill]] if (item, skill) in states else [], now),
            )
            for item, skill in asked
        ]


def _askable(
    deck: Deck, exercises: Sequence[Exercise], context: GeneratorContext
) -> list[tuple[VocabItem, int | None]]:
    """The words any of these exercises can ask, each with its place among new
    ones (lesson, then where it is taught), or ``None`` when it may not be new:
    its kanji are not taught yet (``level`` above 1), as on the device."""
    lesson_of = lesson_lookup(deck)
    lessons = {lesson.key: place for place, lesson in enumerate(deck.lessons)}
    found: dict[str, VocabItem] = {}
    for exercise in exercises:
        for item in exercise.pool(deck, context):
            if isinstance(item, VocabItem):
                found.setdefault(item.id, item)
    order = {word.id: place for place, word in enumerate(deck.vocab)}

    def rank(word: VocabItem) -> int:
        lesson = lesson_of(word)
        return (lessons.get(lesson, len(lessons)) if lesson else len(lessons)) * 100_000 + order.get(word.id, 0)

    return [(word, None if word.level > 1 else rank(word)) for word in found.values()]


def _exercise(key: str) -> Exercise:
    found = get_exercise(key)
    if found is None:
        raise GameError("This question's exercise no longer exists.", 409)
    return found


def _word(deck: Deck, vocab_id: str) -> VocabItem:
    found = next((word for word in deck.vocab if word.id == vocab_id), None)
    if found is None:
        raise GameError("A word of this session is no longer in its deck.", 409)
    return found

