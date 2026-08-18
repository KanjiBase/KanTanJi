"""Registration, login and token verification."""

from __future__ import annotations

import logging

from app.core.config import Settings
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.models.user import User
from app.repositories.json_user_repository import JsonUserRepository

logger = logging.getLogger(__name__)

MIN_PASSWORD_LENGTH = 8
MIN_USERNAME_LENGTH = 3


class AuthError(Exception):
    """Raised for any recoverable authentication problem."""


class AuthService:
    def __init__(self, users: JsonUserRepository, settings: Settings) -> None:
        self._users = users
        self._settings = settings
        if settings.seed_demo_user:
            self._seed_demo_user()

    def _seed_demo_user(self) -> None:
        if self._users.get_by_username(self._settings.demo_username) is not None:
            return
        try:
            self.register(
                self._settings.demo_username,
                self._settings.demo_password,
                display_name="Demo student",
            )
            logger.info("Seeded demo user '%s'", self._settings.demo_username)
        except AuthError as exc:  # pragma: no cover - defensive
            logger.error("Could not seed demo user: %s", exc)

    # -- public API ------------------------------------------------------
    def register(self, username: str, password: str, display_name: str | None = None) -> User:
        username = username.strip()
        if len(username) < MIN_USERNAME_LENGTH:
            raise AuthError(f"Username must be at least {MIN_USERNAME_LENGTH} characters long.")
        if len(password) < MIN_PASSWORD_LENGTH:
            raise AuthError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")

        record = JsonUserRepository.new_record(
            username=username,
            display_name=(display_name or username).strip(),
            password_hash=hash_password(password),
        )
        try:
            self._users.create(record)
        except ValueError as exc:
            raise AuthError(str(exc)) from exc
        return record.to_user()

    def authenticate(self, username: str, password: str) -> User:
        record = self._users.get_by_username(username.strip())
        # Always run the hash comparison so a missing user and a wrong password
        # take a comparable amount of time.
        reference = record.password_hash if record else hash_password("placeholder")
        if not verify_password(password, reference) or record is None:
            raise AuthError("Incorrect username or password.")
        return record.to_user()

    def issue_token(self, user: User) -> tuple[str, int]:
        ttl = self._settings.token_ttl_seconds
        token = create_token(user.id, secret_key=self._settings.secret_key, ttl_seconds=ttl)
        return token, ttl

    def user_from_token(self, token: str) -> User | None:
        user_id = decode_token(token, secret_key=self._settings.secret_key)
        if user_id is None:
            return None
        record = self._users.get_by_id(user_id)
        return record.to_user() if record else None
