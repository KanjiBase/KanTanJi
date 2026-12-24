"""What the learner starred. Changed through ``POST /sync``."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUserDep, FavouriteServiceDep
from app.schemas.favourite import FavouriteListResponse

router = APIRouter(prefix="/favourites", tags=["favourites"])


@router.get("", response_model=FavouriteListResponse)
async def list_favourites(user: CurrentUserDep, favourites: FavouriteServiceDep) -> FavouriteListResponse:
    return FavouriteListResponse(favourites=await favourites.list(user))
