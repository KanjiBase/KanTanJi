"""What the learner knows by now: what the device picks Today's cards from."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Request, Response

from app.api.conditional import conditional
from app.api.deps import CurrentUserDep, ScheduleServiceDep, SessionDep
from app.models.schedule import Schedule

router = APIRouter(prefix="/schedule", tags=["schedule"])


@router.get("", response_model=Schedule)
async def my_schedule(
    user: CurrentUserDep, schedules: ScheduleServiceDep, session: SessionDep, request: Request, response: Response
) -> Schedule | Response:
    """Every item practised so far. Carries an ``ETag``, as the device re-checks
    it on every sync. Changed only by practising (``POST /sync``)."""
    schedule = await schedules.of(uuid.UUID(user.id))
    # The first time asked for, it is made.
    await session.commit()
    return conditional(schedule, request, response)
