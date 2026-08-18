"""FastAPI dependencies.

Repositories and services are created once per process and handed to the routes
through ``Depends``, so tests can override any of them individually.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from app.core.config import Settings, get_settings
from app.models.user import User
from app.repositories.json_deck_repository import JsonDeckRepository
from app.repositories.json_user_repository import JsonUserRepository
from app.services.auth_service import AuthService
from app.services.quiz_service import QuizService

SettingsDep = Annotated[Settings, Depends(get_settings)]


@lru_cache
def _deck_repository() -> JsonDeckRepository:
    return JsonDeckRepository(get_settings().decks_dir)


@lru_cache
def _user_repository() -> JsonUserRepository:
    return JsonUserRepository(get_settings().users_path)


@lru_cache
def _auth_service() -> AuthService:
    return AuthService(_user_repository(), get_settings())


@lru_cache
def _quiz_service() -> QuizService:
    return QuizService(_deck_repository(), get_settings())


def get_deck_repository() -> JsonDeckRepository:
    return _deck_repository()


def get_auth_service() -> AuthService:
    return _auth_service()


def get_quiz_service() -> QuizService:
    return _quiz_service()


DeckRepositoryDep = Annotated[JsonDeckRepository, Depends(get_deck_repository)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
QuizServiceDep = Annotated[QuizService, Depends(get_quiz_service)]


def get_optional_user(
    auth: AuthServiceDep,
    authorization: Annotated[str | None, Header()] = None,
) -> User | None:
    """Resolve the bearer token if one was sent; never fails."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    return auth.user_from_token(authorization.split(" ", 1)[1].strip())


def get_current_user(user: Annotated[User | None, Depends(get_optional_user)]) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


OptionalUserDep = Annotated[User | None, Depends(get_optional_user)]
CurrentUserDep = Annotated[User, Depends(get_current_user)]
