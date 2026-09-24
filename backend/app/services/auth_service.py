"""Registration, login and token verification."""

from __future__ import annotations

import logging

from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.security import JwtConfig, create_access_token, decode_token, hash_password, verify_password
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository

logger = logging.getLogger(__name__)

MIN_PASSWORD_LENGTH = 8
MIN_USERNAME_LENGTH = 3

#: Compared against when the username does not exist, so a missing account and a
#: wrong password take a comparable amount of time.
_DUMMY_HASH = hash_password("not-a-real-password")


class AuthError(Exception):
    """Raised for any recoverable authentication problem."""


def jwt_config(settings: Settings) -> JwtConfig:
    return JwtConfig(
        secret_key=settings.secret_key,
        algorithm=settings.jwt_algorithm,
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
    )


class AuthService:
    def __init__(self, users: UserRepository, settings: Settings) -> None:
        self._users = users
        self._settings = settings

    async def register(
        self,
        username: str,
        password: str,
        display_name: str | None = None,
        role: UserRole = UserRole.student,
    ) -> User:
        username = username.strip()
        if len(username) < MIN_USERNAME_LENGTH:
            raise AuthError(f"Username must be at least {MIN_USERNAME_LENGTH} characters long.")
        if len(password) < MIN_PASSWORD_LENGTH:
            raise AuthError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
        if await self._users.get_by_username(username) is not None:
            raise AuthError(f"Username '{username}' is already taken.")

        try:
            record = await self._users.create(
                username=username,
                display_name=(display_name or username).strip(),
                password_hash=hash_password(password),
                role=role,
            )
        except IntegrityError as exc:
            # Two registrations racing for the same name; the unique index wins.
            raise AuthError(f"Username '{username}' is already taken.") from exc
        return UserRepository.to_domain(record)

    async def authenticate(self, username: str, password: str) -> User:
        record = await self._users.get_by_username(username)
        reference = record.password_hash if record else _DUMMY_HASH
        if not verify_password(password, reference) or record is None:
            raise AuthError("Incorrect username or password.")
        return UserRepository.to_domain(record)

    def issue_token(self, user: User) -> tuple[str, int]:
        ttl = self._settings.access_token_ttl_seconds
        token = create_access_token(user.id, config=jwt_config(self._settings), ttl_seconds=ttl)
        return token, ttl

    async def user_from_token(self, token: str) -> User | None:
        claims = decode_token(token, config=jwt_config(self._settings))
        if claims is None:
            return None
        record = await self._users.get_by_id(claims.subject)
        return UserRepository.to_domain(record) if record else None
