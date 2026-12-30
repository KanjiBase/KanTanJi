from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import AuthServiceDep, ClassFileServiceDep, CurrentUserDep, PersonalTokensDep, SessionDep
from app.schemas.auth import (
    DeleteAccountRequest,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserPublic,
)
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


@router.patch("/me", response_model=UserPublic)
async def update_me(
    payload: UpdateProfileRequest,
    user: CurrentUserDep,
    auth: AuthServiceDep,
    session: SessionDep,
) -> UserPublic:
    try:
        updated = await auth.update_display_name(user.id, payload.display_name)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await session.commit()
    return UserPublic.from_user(updated)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    payload: DeleteAccountRequest,
    user: CurrentUserDep,
    auth: AuthServiceDep,
    files: ClassFileServiceDep,
    session: SessionDep,
) -> Response:
    """Delete your own account, confirmed with your password.

    Irreversible, and everything the account owns goes with it (see
    ``AuthService.delete_account``). Any token already issued for it stops
    working at once, because a token only counts while its user exists.
    """
    digests = await files.digests_owned_by(user)
    try:
        await auth.delete_account(user.id, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await files.forget(digests)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/password", response_model=TokenResponse)
async def change_password(
    payload: ChangePasswordRequest,
    user: CurrentUserDep,
    auth: AuthServiceDep,
    tokens: PersonalTokensDep,
    session: SessionDep,
) -> TokenResponse:
    """Change the password and hand back a fresh token.

    Personal tokens (``/tokens``) are revoked: they last long, and one made by
    whoever had the account must not outlive the new password.

    The old token is *not* invalidated — these are stateless JWTs with no
    revocation list, so anything already issued stays valid until it expires.
    Re-issuing at least means the caller is not left holding a token older than
    the credential change.
    """
    try:
        updated = await auth.change_password(
            user.id, payload.current_password, payload.new_password
        )
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await tokens.revoke_all(updated)
    await session.commit()

    token, ttl = auth.issue_token(updated)
    return TokenResponse(access_token=token, expires_in=ttl, user=UserPublic.from_user(updated))
