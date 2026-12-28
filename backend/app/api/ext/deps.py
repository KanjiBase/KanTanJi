"""Who is calling the external API, and what they may do there."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.api.deps import (
    AuthServiceDep,
    CredentialsDep,
    DeckCatalogDep,
    GardenServiceDep,
    PersonalTokensDep,
    ScheduleServiceDep,
    SessionDep,
    SettingsDep,
    StatsRecorderDep,
)
from app.api.ext.limits import limiter
from app.models.personal_token import SCOPES, Scope
from app.models.user import User
from app.repositories.game_session_repository import GameSessionRepository
from app.services.game_service import GameService
from app.services.personal_tokens import PREFIX


@dataclass(frozen=True)
class Caller:
    user: User
    scopes: tuple[Scope, ...]
    #: The app a personal token was made for; ``None`` for the app's own sign-in.
    app: str | None
    token_id: str | None


async def get_caller(
    credentials: CredentialsDep,
    tokens: PersonalTokensDep,
    auth: AuthServiceDep,
    session: SessionDep,
    settings: SettingsDep,
) -> Caller:
    secret = credentials.credentials if credentials else ""
    caller: Caller | None = None
    if secret.startswith(PREFIX):
        holder = await tokens.holder(secret)
        if holder is not None:
            # When it was last used, even by a request that changes nothing else.
            await session.commit()
            caller = Caller(holder.user, tuple(holder.token.scopes), holder.token.app, holder.token.id)
    elif secret:
        user = await auth.user_from_token(secret)
        if user is not None:
            caller = Caller(user, SCOPES, None, None)
    if caller is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.", headers={"WWW-Authenticate": "Bearer"}
        )
    if not limiter.allow(caller.token_id or caller.user.id, settings.ext_requests_per_minute):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many requests. Wait a minute.", headers={"Retry-After": "60"}
        )
    return caller


def needs(scope: Scope):
    """Dependency factory: the caller, who must hold ``scope``."""

    def guard(caller: Annotated[Caller, Depends(get_caller)]) -> Caller:
        if scope not in caller.scopes:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"This token may not do that (needs {scope}).")
        return caller

    return guard


PracticeCaller = Annotated[Caller, Depends(needs("practice"))]
ReadingCaller = Annotated[Caller, Depends(needs("progress:read"))]
AnyCaller = Annotated[Caller, Depends(get_caller)]


def get_game_service(
    session: SessionDep,
    catalog: DeckCatalogDep,
    schedules: ScheduleServiceDep,
    garden: GardenServiceDep,
    stats: StatsRecorderDep,
    settings: SettingsDep,
) -> GameService:
    return GameService(GameSessionRepository(session), catalog, schedules, garden, stats, settings)


GameServiceDep = Annotated[GameService, Depends(get_game_service)]
