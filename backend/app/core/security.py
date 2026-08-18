"""Password hashing and signed bearer tokens.

Deliberately dependency-free (stdlib only) so the template stays easy to run.
For production, swap `hash_password`/`verify_password` for argon2/bcrypt and the
token helpers for a JWT library -- the rest of the app only talks to this module.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

_PBKDF2_ROUNDS = 200_000
_ALGORITHM = "pbkdf2_sha256"


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


# --------------------------------------------------------------------------
# Passwords
# --------------------------------------------------------------------------
def hash_password(password: str, *, salt: str | None = None) -> str:
    """Return a self-describing hash: ``algo$rounds$salt$digest``."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ROUNDS
    )
    return f"{_ALGORITHM}${_PBKDF2_ROUNDS}${salt}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt, digest = encoded.split("$")
        if algorithm != _ALGORITHM:
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), int(rounds)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate.hex(), digest)


# --------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------
def create_token(subject: str, *, secret_key: str, ttl_seconds: int) -> str:
    payload = {"sub": subject, "exp": int(time.time()) + ttl_seconds}
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(secret_key.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64encode(signature)}"


def decode_token(token: str, *, secret_key: str) -> str | None:
    """Return the token subject, or ``None`` when invalid/expired."""
    try:
        body, signature = token.split(".")
    except ValueError:
        return None

    expected = hmac.new(secret_key.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    if not hmac.compare_digest(_b64encode(expected), signature):
        return None

    try:
        payload = json.loads(_b64decode(body))
    except (ValueError, json.JSONDecodeError):
        return None

    if int(payload.get("exp", 0)) < time.time():
        return None
    return payload.get("sub")
