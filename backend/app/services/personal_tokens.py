"""Personal tokens: keys an outside app acts for its owner with.

They open the external API (``/api/ext``) only, never ``/api/v1``: an app
holding one can play, not change a password, join a class or sit a test.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from common.security import verify_password

from app.models.personal_token import SCOPES, PersonalToken, Scope
from app.models.user import User
from app.repositories.personal_token_repository import PersonalTokenRepository
from app.repositories.user_repository import UserRepository

PREFIX = "ktj_"
#: Tokens in force an account may hold; it bounds what one account can store.
MAX_TOKENS = 20
MAX_DAYS = 365
APP_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
#: Writing ``last_used_at`` on every call would make each game request a write.
USE_GRANULARITY = timedelta(minutes=5)


class PersonalTokenError(Exception):
    """A token that cannot be made."""


class PersonalTokenRefused(PersonalTokenError):
    """Not the account's owner asking."""


@dataclass(frozen=True)
class TokenHolder:
    user: User
    token: PersonalToken


def hash_token(secret: str) -> str:
    # The key is 256 random bits, not a password: a fast hash cannot be
    # brute-forced, and needs no salt to look it up by.
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


class PersonalTokens:
    def __init__(self, tokens: PersonalTokenRepository, users: UserRepository) -> None:
        self._tokens = tokens
        self._users = users

    async def list(self, user: User) -> list[PersonalToken]:
        return await self._tokens.list(user.id)

    async def create(
        self, user: User, *, password: str, name: str, app: str, scopes: list[Scope], days: int | None
    ) -> tuple[PersonalToken, str]:
        """The token and its key, which is never shown again."""
        name = name.strip()
        if not 1 <= len(name) <= 80:
            raise PersonalTokenError("Give the token a name of 1 to 80 characters.")
        if not APP_NAME.match(app):
            raise PersonalTokenError("The app name is lower-case letters, digits and dashes, at most 32.")
        wanted = [scope for scope in SCOPES if scope in scopes]
        if not wanted:
            raise PersonalTokenError("A token needs at least one permission.")
        if days is not None and not 1 <= days <= MAX_DAYS:
            raise PersonalTokenError(f"A token lasts 1 to {MAX_DAYS} days, or until revoked.")
        password_hash = await self._tokens.lock_owner(user.id)
        if password_hash is None or not verify_password(password, password_hash):
            raise PersonalTokenRefused("That is not your current password.")
        if await self._tokens.count(user.id) >= MAX_TOKENS:
            raise PersonalTokenError("This account has too many tokens. Revoke one first.")
        secret = PREFIX + secrets.token_urlsafe(32)
        expires_at = datetime.now(timezone.utc) + timedelta(days=days) if days is not None else None
        token = await self._tokens.add(
            user.id, name=name, app=app, token_hash=hash_token(secret), scopes=list(wanted), expires_at=expires_at
        )
        return token, secret

    async def reissue(self, token_id: str) -> str | None:
        """A new key for a token, which stops the old one working; ``None``
        when the token is gone (revoked). How a game connected by device code
        gets its key: approving made the token, under a key nobody was shown."""
        secret = PREFIX + secrets.token_urlsafe(32)
        if not await self._tokens.set_hash(uuid.UUID(token_id), hash_token(secret)):
            return None
        return secret

    async def revoke(self, user: User, token_id: str) -> bool:
        try:
            parsed = uuid.UUID(token_id)
        except ValueError:
            return False
        return await self._tokens.delete(user.id, parsed)

    async def discard(self, token_ids: list[str]) -> None:
        """Tokens nobody holds a key to: approved for a game that never collected them."""
        if token_ids:
            await self._tokens.delete_ids([uuid.UUID(token_id) for token_id in token_ids])

    async def revoke_all(self, user: User) -> None:
        """When the password changes: whoever made a token with the old one
        (or with a session it opened) loses it too. Under the account's row
        lock, as a token is made, so one being made at the same moment either
        sees the new password or is deleted here."""
        await self._tokens.lock_owner(user.id)
        await self._tokens.delete_all(user.id)

    async def holder(self, secret: str) -> TokenHolder | None:
        """Who a key acts for; ``None`` for a key unknown (or revoked) or expired."""
        if not secret.startswith(PREFIX):
            return None
        stored = await self._tokens.by_hash(hash_token(secret))
        now = datetime.now(timezone.utc)
        if stored is None:
            return None
        token = stored.token
        if token.expires_at is not None and token.expires_at <= now:
            return None
        record = await self._users.get_by_id(stored.user_id)
        if record is None:
            return None
        if token.last_used_at is None or now - token.last_used_at >= USE_GRANULARITY:
            await self._tokens.mark_used(token.id, now)
        return TokenHolder(UserRepository.to_domain(record), token)
