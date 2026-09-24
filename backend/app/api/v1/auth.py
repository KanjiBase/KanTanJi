from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.api.deps import AuthServiceDep, CurrentUserDep, SessionDep
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserPublic
from app.services.auth_service import AuthError

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest, auth: AuthServiceDep, session: SessionDep
) -> TokenResponse:
    try:
        user = await auth.register(
            payload.username, payload.password, payload.display_name, payload.role
        )
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    await session.commit()

    token, ttl = auth.issue_token(user)
    return TokenResponse(access_token=token, expires_in=ttl, user=UserPublic.from_user(user))


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, auth: AuthServiceDep) -> TokenResponse:
    try:
        user = await auth.authenticate(payload.username, payload.password)
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    token, ttl = auth.issue_token(user)
    return TokenResponse(access_token=token, expires_in=ttl, user=UserPublic.from_user(user))


@router.get("/me", response_model=UserPublic)
async def me(user: CurrentUserDep) -> UserPublic:
    return UserPublic.from_user(user)
