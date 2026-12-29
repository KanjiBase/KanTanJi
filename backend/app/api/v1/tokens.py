"""The account's personal tokens, for outside apps on the external API.

Managed with the account's own sign-in: a personal token cannot make another.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import ConnectServiceDep, CurrentUserDep, PersonalTokensDep, SessionDep
from app.schemas.connect import ConnectApproval, ConnectPending
from app.schemas.personal_token import PersonalTokenCreate, PersonalTokenCreated, PersonalTokenListResponse
from app.services.game_connect import ConnectError
from app.services.personal_tokens import PersonalTokenError, PersonalTokenRefused

router = APIRouter(prefix="/tokens", tags=["tokens"])


@router.get("", response_model=PersonalTokenListResponse)
async def list_tokens(user: CurrentUserDep, tokens: PersonalTokensDep) -> PersonalTokenListResponse:
    return PersonalTokenListResponse(tokens=await tokens.list(user))


@router.post("", response_model=PersonalTokenCreated, status_code=status.HTTP_201_CREATED)
async def create_token(
    payload: PersonalTokenCreate, user: CurrentUserDep, tokens: PersonalTokensDep, session: SessionDep
) -> PersonalTokenCreated:
    try:
        token, secret = await tokens.create(
            user, password=payload.password, name=payload.name, app=payload.app, scopes=payload.scopes, days=payload.days
        )
    except PersonalTokenRefused as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except PersonalTokenError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    await session.commit()
    return PersonalTokenCreated(token=token, secret=secret)


@router.get("/connect/{user_code}", response_model=ConnectPending)
async def connect_request(user_code: str, user: CurrentUserDep, connecting: ConnectServiceDep) -> ConnectPending:
    """What a game asking to be connected wants, before it is approved."""
    try:
        found = await connecting.pending(user_code)
    except ConnectError as exc:
        raise HTTPException(exc.status, detail=str(exc)) from exc
    return ConnectPending(app=found.app, name=found.name, scopes=found.scopes, expires_at=found.expires_at)


@router.post("/connect/{user_code}", status_code=status.HTTP_204_NO_CONTENT)
async def approve_connect(
    user_code: str, payload: ConnectApproval, user: CurrentUserDep, connecting: ConnectServiceDep, session: SessionDep
) -> Response:
    try:
        await connecting.approve(user, user_code, password=payload.password, scopes=payload.scopes)
    except ConnectError as exc:
        raise HTTPException(exc.status, detail=str(exc)) from exc
    except PersonalTokenRefused as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except PersonalTokenError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/connect/{user_code}", status_code=status.HTTP_204_NO_CONTENT)
async def deny_connect(
    user_code: str, user: CurrentUserDep, connecting: ConnectServiceDep, session: SessionDep
) -> Response:
    try:
        await connecting.deny(user, user_code)
    except ConnectError as exc:
        raise HTTPException(exc.status, detail=str(exc)) from exc
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_token(token_id: str, user: CurrentUserDep, tokens: PersonalTokensDep, session: SessionDep) -> Response:
    if not await tokens.revoke(user, token_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such token.")
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
