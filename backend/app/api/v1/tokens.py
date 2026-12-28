"""The account's personal tokens, for outside apps on the external API.

Managed with the account's own sign-in: a personal token cannot make another.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import CurrentUserDep, PersonalTokensDep, SessionDep
from app.schemas.personal_token import PersonalTokenCreate, PersonalTokenCreated, PersonalTokenListResponse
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


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_token(token_id: str, user: CurrentUserDep, tokens: PersonalTokensDep, session: SessionDep) -> Response:
    if not await tokens.revoke(user, token_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No such token.")
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
