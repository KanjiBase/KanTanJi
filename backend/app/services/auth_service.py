"""Registration, login and token verification."""

from __future__ import annotations

import logging

from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.db import models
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

    async def update_display_name(self, user_id: str, display_name: str) -> User:
        """Rename what other people see. The username itself never changes.

        Usernames are the login handle and are referenced all over the teaching
        side; the display name is cosmetic, so this is the one piece of identity
        a learner can edit themselves.
        """
        cleaned = " ".join(display_name.split())
        if not cleaned:
            raise AuthError("Give yourself a display name.")

        record = await self._users.get_by_id(user_id)
        if record is None:
            raise AuthError("Account not found.")
        record.display_name = cleaned[:64]
        return UserRepository.to_domain(record)

    async def change_password(self, user_id: str, current: str, new: str) -> User:
        """Replace the password, after proving you know the current one."""
        record = await self._users.get_by_id(user_id)
        if record is None:
            raise AuthError("Account not found.")
        # Checked even though the request is authenticated: otherwise anyone who
        # picked up an unlocked session could lock the owner out of the account.
        if not verify_password(current, record.password_hash):
            raise AuthError("That is not your current password.")
        if len(new) < MIN_PASSWORD_LENGTH:
            raise AuthError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
        if verify_password(new, record.password_hash):
            raise AuthError("That is already your password.")

        record.password_hash = hash_password(new)
        logger.info("Password changed for user %s", user_id)
        return UserRepository.to_domain(record)

    async def delete_account(self, user_id: str, password: str) -> None:
        """Delete the account and everything that belongs to it.

        The password is asked for even though the request is authenticated, for
        the same reason as when changing it: a borrowed, unlocked session must
        not be enough to destroy someone's work.

        Everything goes in one statement, through ``ON DELETE CASCADE`` on every
        foreign key to ``users``: decks, the garden, class memberships, homework
        attempts, synced receipts — and, for a teacher, the classes they run,
        with those classes' homework and tests. The last administrator cannot
        delete themselves, or the admin-only features would become unreachable.
        """
        record = await self._users.get_by_id(user_id)
        if record is None:
            raise AuthError("Account not found.")
        if not verify_password(password, record.password_hash):
            raise AuthError("That is not your password.")
        if record.role == models.UserRole.admin and await self._users.count_admins() <= 1:
            raise AuthError(
                "You are the only administrator. Make someone else an administrator first."
            )
        await self._users.delete(record)
        logger.info("Account %s deleted at its owner's request", user_id)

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
