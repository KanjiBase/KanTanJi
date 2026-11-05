"""Garden minigame endpoints. Every route needs a signed-in user, because the
garden and the bamboo balance are stored per account."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUserDep, GardenServiceDep, SessionDep
from app.schemas.garden import (
    ChestResponse,
    GardenResponse,
    GroundRequest,
    PlaceItemRequest,
    ShopResponse,
    UpdateItemRequest,
)
from app.services.garden_service import GardenError

router = APIRouter(prefix="/garden", tags=["garden"])


def _bad_request(exc: GardenError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("", response_model=GardenResponse)
async def get_garden(
    user: CurrentUserDep, garden: GardenServiceDep, session: SessionDep
) -> GardenResponse:
    state = await garden.get_garden(user.id)
    # A first visit creates the garden row. Reading never changes the health —
    # that is derived, not stored — so this commit only ever persists creation.
    await session.commit()
    return GardenResponse.from_garden(state)


@router.get("/shop", response_model=ShopResponse)
async def get_shop(user: CurrentUserDep, garden: GardenServiceDep) -> ShopResponse:
    return ShopResponse(plants=await garden.catalogue(), rules=garden.rules())


@router.post("/items", response_model=GardenResponse, status_code=status.HTTP_201_CREATED)
async def place_item(
    payload: PlaceItemRequest,
    user: CurrentUserDep,
    garden: GardenServiceDep,
    session: SessionDep,
) -> GardenResponse:
    try:
        updated = await garden.place(
            user.id,
            plant_id=payload.plant_id,
            x=payload.x,
            y=payload.y,
            scale=payload.scale,
            from_inventory=payload.from_inventory,
        )
    except GardenError as exc:
        raise _bad_request(exc) from exc
    await session.commit()
    return GardenResponse.from_garden(updated)


@router.patch("/items/{item_id}", response_model=GardenResponse)
async def update_item(
    item_id: int,
    payload: UpdateItemRequest,
    user: CurrentUserDep,
    garden: GardenServiceDep,
    session: SessionDep,
) -> GardenResponse:
    """Move, resize or restack. Rearranging what you already own is free."""
    try:
        updated = await garden.update_item(
            user.id,
            item_id,
            x=payload.x,
            y=payload.y,
            scale=payload.scale,
            bring_to_front=payload.bring_to_front,
            send_to_back=payload.send_to_back,
        )
    except GardenError as exc:
        raise _bad_request(exc) from exc
    await session.commit()
    return GardenResponse.from_garden(updated)


@router.delete("/items/{item_id}", response_model=GardenResponse)
async def remove_item(
    item_id: int,
    user: CurrentUserDep,
    garden: GardenServiceDep,
    session: SessionDep,
) -> GardenResponse:
    try:
        updated = await garden.remove_item(user.id, item_id)
    except GardenError as exc:
        raise _bad_request(exc) from exc
    await session.commit()
    return GardenResponse.from_garden(updated)


@router.delete("/items", response_model=GardenResponse)
async def clear_garden(
    user: CurrentUserDep, garden: GardenServiceDep, session: SessionDep
) -> GardenResponse:
    """Empty the scene, refunding everything. Starting over is not a penalty."""
    updated = await garden.clear_all(user.id)
    await session.commit()
    return GardenResponse.from_garden(updated)


@router.post("/chests/open", response_model=ChestResponse)
async def open_chest(
    user: CurrentUserDep, garden: GardenServiceDep, session: SessionDep
) -> ChestResponse:
    """Open one chest. The roll happens here, never on the device, so a chest
    needs a connection — and a retried request cannot open the same one twice,
    because each opening takes a chest."""
    try:
        plant, updated = await garden.open_chest(user.id)
    except GardenError as exc:
        raise _bad_request(exc) from exc
    await session.commit()
    return ChestResponse(
        plant=plant, rarity=plant.rarity, garden=GardenResponse.from_garden(updated)
    )


@router.put("/ground", response_model=GardenResponse)
async def set_ground(
    payload: GroundRequest,
    user: CurrentUserDep,
    garden: GardenServiceDep,
    session: SessionDep,
) -> GardenResponse:
    updated = await garden.set_ground(user.id, payload.ground)
    await session.commit()
    return GardenResponse.from_garden(updated)
