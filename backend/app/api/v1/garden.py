"""Garden minigame endpoints. Every route needs a signed-in user, because the
garden and the bamboo balance are stored per account."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import ChestServiceDep, CurrentUserDep, GardenServiceDep, SessionDep
from app.schemas.garden import (
    CardDropPublic,
    CardPublic,
    ChestListResponse,
    ChestResponse,
    ChestTypePublic,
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


@router.get("/chests", response_model=ChestListResponse)
async def list_chests(
    user: CurrentUserDep, chests: ChestServiceDep, garden: GardenServiceDep
) -> ChestListResponse:
    """The kinds of chest (``data/chests.json``): what each drops and costs,
    with the earned chests waiting and the bamboo to buy others with."""
    state = await garden.get_garden(user.id)
    return ChestListResponse(
        chests=[
            ChestTypePublic(
                id=chest.id,
                name=chest.name,
                earned=chest.earned,
                cost=chest.cost,
                drops=chest.drops,
                drop_rates=chests.rates(chest),
                practice_min_ratio=chest.for_practice.min_ratio if chest.for_practice else None,
            )
            for chest in chests.types()
        ],
        earned=state.chests,
        owned=state.owned_chests,
        bamboo=state.bamboo,
    )


async def _open(chests, session, user_id: str, chest_id: str | None, owned: bool = False) -> ChestResponse:
    try:
        opened = await chests.open(user_id, chest_id, owned=owned)
    except GardenError as exc:
        raise _bad_request(exc) from exc
    await session.commit()
    first = opened.items[0] if opened.items else None
    return ChestResponse(
        chest=opened.chest.id,
        plant=first,
        rarity=first.rarity if first else None,
        items=opened.items,
        cards=[
            CardDropPublic(card=CardPublic.of(drop.card), rarity=drop.rarity, new=drop.new)
            for drop in opened.cards
        ],
        garden=GardenResponse.from_garden(opened.garden),
    )


@router.post("/chests/open", response_model=ChestResponse)
async def open_chest(user: CurrentUserDep, chests: ChestServiceDep, session: SessionDep) -> ChestResponse:
    """Open one earned (streak) chest. The roll happens here, never on the
    device, so a chest needs a connection — and a retried request cannot open
    the same one twice, because each opening takes a chest."""
    return await _open(chests, session, user.id, None)


@router.post("/chests/{chest_id}/open", response_model=ChestResponse)
async def open_chest_of(
    chest_id: str,
    user: CurrentUserDep,
    chests: ChestServiceDep,
    session: SessionDep,
    owned: bool = False,
) -> ChestResponse:
    """Open a chest of one kind. The earned one takes a streak chest; any other
    is, with ``?owned=true``, one the user was given (for practice), and
    otherwise bought for its cost in bamboo and opened at once."""
    return await _open(chests, session, user.id, chest_id, owned)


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
