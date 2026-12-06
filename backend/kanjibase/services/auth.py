"""Accounts for the data server (separate from the mobile app's users)."""

from __future__ import annotations

from kanjibase.core.config import Settings
from kanjibase.core.errors import Conflict, Forbidden, InvalidData
from kanjibase.core.security import JwtConfig, create_access_token, decode_token, hash_password, verify_password
from kanjibase.db.models import User, UserRole
from kanjibase.repositories import UserRepository


class AuthService:
    def __init__(self, users: UserRepository, settings: Settings) -> None:
        self.users = users
        self.settings = settings
        self.jwt = JwtConfig(settings.secret_key, settings.jwt_algorithm, settings.jwt_issuer, settings.jwt_audience)

    def token_for(self, user: User) -> str:
        return create_access_token(user.id, config=self.jwt, ttl_seconds=self.settings.access_token_ttl_seconds)

    async def user_from_token(self, token: str) -> User | None:
        claims = decode_token(token, config=self.jwt)
        if claims is None:
            return None
        user = await self.users.get(claims.subject)
        return user if user and user.active else None

    async def login(self, username: str, password: str) -> User:
        user = await self.users.by_username(username.strip())
        if user is None or not user.active or not verify_password(password, user.password_hash):
            raise Forbidden("Wrong username or password.")
        return user

    async def create_user(
        self,
        *,
        username: str,
        password: str,
        display_name: str = "",
        email: str | None = None,
        role: UserRole = UserRole.contributor,
    ) -> User:
        username = username.strip()
        if len(username) < 3:
            raise InvalidData("Username must have at least 3 characters.")
        if len(password) < 8:
            raise InvalidData("Password must have at least 8 characters.")
        if await self.users.by_username(username):
            raise Conflict(f"Username {username!r} is taken.")
        return await self.users.add(
            User(
                username=username,
                display_name=display_name.strip() or username,
                email=email,
                password_hash=hash_password(password),
                role=role,
            )
        )

    async def change_password(self, user: User, current: str, new: str) -> None:
        if not verify_password(current, user.password_hash):
            raise Forbidden("The current password is wrong.")
        self.set_password(user, new)

    def set_password(self, user: User, password: str) -> None:
        if len(password) < 8:
            raise InvalidData("Password must have at least 8 characters.")
        user.password_hash = hash_password(password)

    async def ensure_admin(self) -> User | None:
        """Create the bootstrap admin from the environment if it does not exist yet.

        An existing account is left alone, so a password changed in the UI
        survives restarts (the env password is only the initial one).
        """
        username = self.settings.admin_username.strip()
        if not self.settings.admin_password or await self.users.by_username(username):
            return None
        return await self.create_user(
            username=username,
            password=self.settings.admin_password,
            display_name="Administrator",
            role=UserRole.admin,
        )
