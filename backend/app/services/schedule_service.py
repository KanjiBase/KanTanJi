"""What each learner knows by now, worked out from their answers.

Every answer about an item counts, whichever exercise it was given in; a
test's questions are about no item. After a session the whole history of the
items in it is gone through again instead of adding the new answer to the old
state, so practice that syncs late or out of order ends in the same place.
Reviews brought over from Anki are answers too.

A learner whose schedule was never made, or was made by an earlier version of
the algorithm, gets it from all their answers the first time it is asked for.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from itertools import groupby

from app.models.schedule import ItemState, Schedule
from app.repositories.schedule_repository import Answered, ScheduleRepository
from app.services import fsrs

_DAY = 86_400


class ScheduleService:
    def __init__(self, schedules: ScheduleRepository) -> None:
        self._schedules = schedules

    async def answered(self, user_id: uuid.UUID, about: Iterable[tuple[str, str]]) -> None:
        """New answers about these (item, skill) have been recorded."""
        about = set(about)
        if not about:
            return
        await self._schedules.lock(user_id)
        await self._schedules.save(user_id, states_after(await self._schedules.answers(user_id, about)))

    async def of(self, user_id: uuid.UUID) -> Schedule:
        if await self._schedules.built_version(user_id) != fsrs.VERSION:
            await self.rebuild(user_id)
        return Schedule(
            states=await self._schedules.states(user_id),
            last_cards_at=await self._schedules.last_self_graded_at(user_id),
        )

    async def rebuild(self, user_id: uuid.UUID) -> int:
        """From every answer; returns of how many items and skills."""
        await self._schedules.lock(user_id)
        states = states_after(await self._schedules.answers(user_id))
        await self._schedules.clear(user_id)
        await self._schedules.save(user_id, states)
        await self._schedules.set_built_version(user_id, fsrs.VERSION)
        return len(states)

    async def rebuild_all(self) -> int:
        learners = await self._schedules.learners()
        for user_id in learners:
            await self.rebuild(user_id)
        return len(learners)


def states_after(answers: list[Answered]) -> list[ItemState]:
    """Where these answers lead, given sorted by item, skill and time."""
    states = []
    for (item, skill), history in groupby(answers, key=lambda one: (one.item, one.skill)):
        memory, last, reviews, lapses = None, None, 0, 0
        for answer in history:
            rating = fsrs.rating_of(answer.credit)
            days = (answer.answered_at - last).total_seconds() / _DAY if last else 0
            lapses += memory is not None and rating == "again"
            memory = fsrs.review(memory, rating, days)
            last = answer.answered_at
            reviews += 1
        states.append(
            ItemState(
                item=item, skill=skill, stability=memory.stability, difficulty=memory.difficulty,
                last_reviewed_at=last, reviews=reviews, lapses=lapses,
            )
        )
    return states
