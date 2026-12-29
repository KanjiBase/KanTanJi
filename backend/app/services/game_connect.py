"""Connecting an outside game by device code, so it never sees the password.

The game asks for a code (``start``) and shows the user code; the learner,
signed in to KanTanJi, approves it with their password (``approve``), which
makes a personal token exactly as ``PersonalTokens.create`` does; the game,
polling with its device code, collects that token's key once (``poll``).

Only a hash of the device code is kept. The token is made when approved
under a key nobody is shown, and given its real key when collected, so no
key waits in the database for the game to fetch.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.models.personal_token import Scope
from app.models.user import User
from app.repositories.connect_repository import ConnectRepository, StoredConnect
from app.services.personal_tokens import PersonalTokens, hash_token

#: How long a code can be approved and collected.
CODE_SECONDS = 600
#: How often a game may poll.
POLL_SECONDS = 5
#: No look-alikes: no 0/O, no 1/I/L.
USER_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
USER_CODE_LENGTH = 8
#: Codes over this long ago are dropped when another is made.
KEEP_ENDED = timedelta(days=1)


class ConnectError(Exception):
    """A request that cannot be done; ``status`` is the HTTP status it means,
    and ``reason`` why a code ended (``expired``, ``denied`` or ``collected``)."""

    def __init__(self, message: str, status: int, reason: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.reason = reason


@dataclass(frozen=True)
class Started:
    device_code: str
    user_code: str
    expires_in: int
    interval: int


@dataclass(frozen=True)
class Polled:
    status: str
    token: str | None = None
    app: str | None = None
    scopes: list[str] | None = None


def shown(user_code: str) -> str:
    """As the learner reads and types it: ``XXXX-XXXX``."""
    return f"{user_code[:4]}-{user_code[4:]}"


def normalized(typed: str) -> str | None:
    """The stored form of a user code typed any way (lower case, with or
    without its dash), or ``None`` when it cannot be one."""
    code = typed.replace("-", "").replace(" ", "").upper()
    if len(code) != USER_CODE_LENGTH or any(char not in USER_CODE_ALPHABET for char in code):
        return None
    return code


class ConnectService:
    def __init__(self, requests: ConnectRepository, tokens: PersonalTokens) -> None:
        self._requests = requests
        self._tokens = tokens

    async def start(self, *, app: str, name: str, scopes: list[Scope], now: datetime | None = None) -> Started:
        now = now or datetime.now(timezone.utc)
        if not name.strip():
            raise ConnectError("Name the game in 1 to 60 characters.", 422)
        await self._tokens.discard(await self._requests.lock_uncollected_tokens(now))
        await self._requests.delete_expired_before(now - KEEP_ENDED)
        device_code = secrets.token_urlsafe(32)
        user_code = await self._free_user_code()
        await self._requests.add(
            device_code_hash=hash_token(device_code), user_code=user_code, app=app, name=name.strip(),
            scopes=list(dict.fromkeys(scopes)), expires_at=now + timedelta(seconds=CODE_SECONDS),
        )
        return Started(device_code=device_code, user_code=shown(user_code), expires_in=CODE_SECONDS, interval=POLL_SECONDS)

    async def poll(self, device_code: str, *, now: datetime | None = None) -> Polled:
        now = now or datetime.now(timezone.utc)
        found = await self._requests.by_device_code_hash(hash_token(device_code))
        if found is None:
            raise ConnectError("There is no such code.", 404)
        if found.status in ("denied", "collected") or found.expires_at <= now:
            if found.status == "approved" and found.token_id:
                await self._tokens.discard([found.token_id])
            raise ConnectError(_ended(found, now), 410, _why_ended(found, now))
        if found.last_polled_at is not None and now - found.last_polled_at < timedelta(seconds=POLL_SECONDS):
            raise ConnectError(f"Ask at most every {POLL_SECONDS} seconds.", 429)
        await self._requests.mark_polled(found.id, now)
        if found.status == "pending":
            return Polled(status="pending")
        secret = await self._tokens.reissue(found.token_id) if found.token_id else None
        if secret is None:
            raise ConnectError("The token was revoked before the game collected it.", 410, "denied")
        await self._requests.collected(found.id)
        return Polled(status="approved", token=secret, app=found.app, scopes=found.scopes)

    async def pending(self, user_code: str, *, now: datetime | None = None) -> StoredConnect:
        """The request a learner is about to approve or deny."""
        return _open(await self._find(user_code), now)

    async def approve(
        self, user: User, user_code: str, *, password: str, scopes: list[Scope], now: datetime | None = None
    ) -> None:
        found = _open(await self._find(user_code), now)
        if not set(scopes) <= set(found.scopes):
            raise ConnectError("Approving can drop permissions the game asked for, never add one.", 422)
        # The account's lock first, as every token is made; then this request,
        # which another approval may have decided in the meantime.
        token, _ = await self._tokens.create(
            user, password=password, name=found.name, app=found.app, scopes=scopes, days=None
        )
        locked = _open(await self._requests.by_user_code(found.user_code, lock=True), now)
        await self._requests.approve(locked.id, user_id=user.id, token_id=token.id, scopes=list(token.scopes))

    async def deny(self, user: User, user_code: str, *, now: datetime | None = None) -> None:
        found = _open(await self._find(user_code, lock=True), now)
        await self._requests.deny(found.id, user_id=user.id)

    async def _find(self, user_code: str, *, lock: bool = False) -> StoredConnect | None:
        code = normalized(user_code)
        return await self._requests.by_user_code(code, lock=lock) if code else None

    async def _free_user_code(self) -> str:
        while True:
            code = "".join(secrets.choice(USER_CODE_ALPHABET) for _ in range(USER_CODE_LENGTH))
            if not await self._requests.user_code_taken(code):
                return code


def _open(found: StoredConnect | None, now: datetime | None) -> StoredConnect:
    now = now or datetime.now(timezone.utc)
    if found is None:
        raise ConnectError("There is no such code.", 404)
    if found.status != "pending" or found.expires_at <= now:
        raise ConnectError(_ended(found, now), 410, _why_ended(found, now))
    return found


def _ended(found: StoredConnect, now: datetime) -> str:
    if found.status == "collected":
        return "This code was used already."
    if found.status == "denied":
        return "This code was denied."
    if found.status == "approved" and found.expires_at > now:
        return "This code was approved already."
    return "This code has expired. Ask the game for a new one."


def _why_ended(found: StoredConnect, now: datetime) -> str | None:
    if found.status in ("collected", "denied"):
        return found.status
    if found.expires_at <= now:
        return "expired"
    return None
