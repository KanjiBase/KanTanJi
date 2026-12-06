"""Offline sync: a device hands in what it queued while it had no connection."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

from app.api.deps import CurrentUserDep, GardenServiceDep, SessionDep, SyncServiceDep
from app.schemas.garden import GardenResponse
from app.schemas.sync import SyncRequest, SyncResponse

router = APIRouter(prefix="/sync", tags=["sync"])


@router.post("", response_model=SyncResponse)
async def sync(
    payload: SyncRequest,
    user: CurrentUserDep,
    sync_service: SyncServiceDep,
    garden: GardenServiceDep,
    session: SessionDep,
) -> SyncResponse:
    """Apply a batch of queued operations, in order, and return the result of each.

    Always answers 200 with one result per operation, even when some were
    rejected: a rejection is a normal outcome the device has to show, not a
    failure of the request. Sending the same batch twice is safe.
    """
    results = await sync_service.apply(user, payload.operations)
    state = await garden.get_garden(user.id)
    # One commit for the whole batch; each operation already ran in its own
    # savepoint, so the rejected ones are not part of what is committed.
    await session.commit()
    return SyncResponse(
        results=results,
        garden=GardenResponse.from_garden(state),
        server_time=datetime.now(timezone.utc),
    )
