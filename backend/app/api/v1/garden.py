"""Garden minigame endpoints. Every route needs a signed-in user, because the
garden and the bamboo balance are stored per account."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUserDep, GardenServiceDep
from app.schemas.garden import GardenResponse, PlantRequest, ShopResponse
from app.services.garden_service import GardenError

router = APIRouter(prefix="/garden", tags=["garden"])


@router.get("", response_model=GardenResponse)
def get_garden(user: CurrentUserDep, garden: GardenServiceDep) -> GardenResponse:
    return GardenResponse.from_garden(garden.get_garden(user.id), garden.size)


@router.get("/shop", response_model=ShopResponse)
def get_shop(user: CurrentUserDep, garden: GardenServiceDep) -> ShopResponse:
    return ShopResponse(plants=garden.catalogue())


@router.post("/tiles", response_model=GardenResponse)
def plant_tile(
    payload: PlantRequest, user: CurrentUserDep, garden: GardenServiceDep
) -> GardenResponse:
    try:
        updated = garden.plant(user.id, payload.x, payload.y, payload.plant_id)
    except GardenError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return GardenResponse.from_garden(updated, garden.size)


@router.delete("/tiles/{x}/{y}", response_model=GardenResponse)
def clear_tile(x: int, y: int, user: CurrentUserDep, garden: GardenServiceDep) -> GardenResponse:
    try:
        updated = garden.clear(user.id, x, y)
    except GardenError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return GardenResponse.from_garden(updated, garden.size)
