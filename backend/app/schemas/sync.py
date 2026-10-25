"""Shapes for `POST /sync`. The operations themselves live in `app.models.sync`."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.sync import MAX_OPERATIONS, OperationResult
from app.schemas.garden import GardenResponse


class SyncRequest(BaseModel):
    #: Kept loose on purpose and validated one at a time by the service. If the
    #: list were typed, one malformed operation — say, from an older version of
    #: the app — would fail the whole request with a 422, every time, and the
    #: device's queue would be stuck behind it for good.
    operations: list[dict] = Field(max_length=MAX_OPERATIONS)


class SyncResponse(BaseModel):
    results: list[OperationResult]
    #: The garden after everything was applied — the device replaces its own
    #: copy with this, which is what settles any disagreement.
    garden: GardenResponse
    server_time: datetime
