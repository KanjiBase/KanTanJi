"""What the account chose in the app. Changed through ``POST /sync``."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUserDep, PreferenceServiceDep
from app.schemas.preference import PreferenceListResponse

router = APIRouter(prefix="/preferences", tags=["preferences"])


@router.get("", response_model=PreferenceListResponse)
async def list_preferences(
    user: CurrentUserDep, preferences: PreferenceServiceDep
) -> PreferenceListResponse:
    return PreferenceListResponse(preferences=await preferences.list(user))
