"""State of the public downloads, and rebuilding them on request."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from kanjibase.api.deps import OptionalUserDep, ReviewerDep, SessionDep, SettingsDep
from kanjibase.db.models import REVIEW_ROLES
from kanjibase.services.publishing import publishing_status, request_build

router = APIRouter(prefix="/publishing", tags=["publishing"])


class BuildIn(BaseModel):
    #: Rebuild every file instead of only what changed or failed.
    force: bool = False


@router.get("")
async def status(user: OptionalUserDep, session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    return await publishing_status(session, settings, details=user is not None and user.role in REVIEW_ROLES)


@router.post("/build", status_code=202)
async def build(body: BuildIn, _: ReviewerDep, session: SessionDep, settings: SettingsDep) -> dict[str, Any]:
    await request_build(session, force=body.force, settings=settings)
    return await publishing_status(session, settings, details=True)
