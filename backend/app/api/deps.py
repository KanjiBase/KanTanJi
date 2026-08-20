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
from app.repositories.json_custom_deck_repository import JsonCustomDeckRepository
from app.repositories.json_deck_repository import JsonDeckRepository
from app.repositories.json_garden_repository import JsonGardenRepository
from app.repositories.json_user_repository import JsonUserRepository
from app.services.auth_service import AuthService
from app.services.deck_catalog import DeckCatalog
from app.services.garden_service import GardenService
from app.services.quiz_service import QuizService

SettingsDep = Annotated[Settings, Depends(get_settings)]


@lru_cache
def _deck_repository() -> JsonDeckRepository:
    return JsonDeckRepository(get_settings().decks_dir)


@lru_cache
def _custom_deck_repository() -> JsonCustomDeckRepository:
    return JsonCustomDeckRepository(get_settings().custom_decks_path)


@lru_cache
def _user_repository() -> JsonUserRepository:
    return JsonUserRepository(get_settings().users_path)


@lru_cache
def _garden_repository() -> JsonGardenRepository:
    return JsonGardenRepository(get_settings().gardens_path)


@lru_cache
def _deck_catalog() -> DeckCatalog:
    return DeckCatalog(_deck_repository(), _custom_deck_repository())


@lru_cache
def _auth_service() -> AuthService:
    return AuthService(_user_repository(), get_settings())


@lru_cache
def _garden_service() -> GardenService:
    return GardenService(_garden_repository(), get_settings())


@lru_cache
def _quiz_service() -> QuizService:
    # The garden is the reward sink: scoring points pays out bamboo.
    return QuizService(_deck_catalog(), get_settings(), rewards=_garden_service())


def get_deck_catalog() -> DeckCatalog:
    return _deck_catalog()


def get_auth_service() -> AuthService:
    return _auth_service()


def get_quiz_service() -> QuizService:
    return _quiz_service()


def get_garden_service() -> GardenService:
    return _garden_service()


DeckCatalogDep = Annotated[DeckCatalog, Depends(get_deck_catalog)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
QuizServiceDep = Annotated[QuizService, Depends(get_quiz_service)]
GardenServiceDep = Annotated[GardenService, Depends(get_garden_service)]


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
