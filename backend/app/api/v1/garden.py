"""Garden minigame endpoints. Every route needs a signed-in user, because the
garden and the bamboo balance are stored per account."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUserDep, GardenServiceDep, SessionDep
from app.schemas.garden import GardenResponse, PlantRequest, ShopResponse
from app.services.garden_service import GardenError

router = APIRouter(prefix="/garden", tags=["garden"])


@router.get("", response_model=GardenResponse)
async def get_garden(
    user: CurrentUserDep, garden: GardenServiceDep, session: SessionDep
) -> GardenResponse:
    state = await garden.get_garden(user.id)
    # A first visit creates the garden row.
    await session.commit()
    return GardenResponse.from_garden(state, garden.size)


@router.get("/shop", response_model=ShopResponse)
async def get_shop(user: CurrentUserDep, garden: GardenServiceDep) -> ShopResponse:
    return ShopResponse(plants=await garden.catalogue())


@router.post("/tiles", response_model=GardenResponse)
async def plant_tile(
    payload: PlantRequest,
    user: CurrentUserDep,
    garden: GardenServiceDep,
    session: SessionDep,
) -> GardenResponse:
    try:
        updated = await garden.plant(user.id, payload.x, payload.y, payload.plant_id)
    except GardenError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await session.commit()
    return GardenResponse.from_garden(updated, garden.size)


@router.delete("/tiles/{x}/{y}", response_model=GardenResponse)
async def clear_tile(
    x: int,
    y: int,
    user: CurrentUserDep,
    garden: GardenServiceDep,
    session: SessionDep,
) -> GardenResponse:
    try:
        updated = await garden.clear(user.id, x, y)
    except GardenError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await session.commit()
    return GardenResponse.from_garden(updated, garden.size)
