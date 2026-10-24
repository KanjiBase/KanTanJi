"""Password hashing and JSON Web Tokens, shared by both server parts.

The mobile API (``app``) and the data server (``kanjibase``) keep separate user
tables but hash and sign the same way; ``app.core.security`` and
``kanjibase.core.security`` re-export this module.

Tokens are signed JWTs (RFC 7519) issued by PyJWT. Everything token-shaped in
the app goes through :func:`create_access_token` / :func:`decode_token`, so
switching to asymmetric signing (RS256 with a key pair) later means changing
this module and nothing else.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt

logger = logging.getLogger(__name__)

_PBKDF2_ROUNDS = 200_000
_ALGORITHM = "pbkdf2_sha256"

#: Distinguishes access tokens from any other token type added later
#: (refresh, password reset, ...), so one can never be replayed as another.
ACCESS_TOKEN_TYPE = "access"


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
@dataclass(frozen=True)
class TokenClaims:
    subject: str
    issued_at: datetime
    expires_at: datetime
    token_id: str


@dataclass(frozen=True)
class JwtConfig:
    secret_key: str
    algorithm: str
    issuer: str
    audience: str


def create_access_token(subject: str, *, config: JwtConfig, ttl_seconds: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iss": config.issuer,
        "aud": config.audience,
        "iat": now,
        "nbf": now,
        "exp": now + timedelta(seconds=ttl_seconds),
        "jti": uuid.uuid4().hex,
        "typ": ACCESS_TOKEN_TYPE,
    }
    return jwt.encode(payload, config.secret_key, algorithm=config.algorithm)


def decode_token(token: str, *, config: JwtConfig) -> TokenClaims | None:
    """Validate a token and return its claims, or ``None`` when it is not usable."""
    try:
        payload = jwt.decode(
            token,
            config.secret_key,
            algorithms=[config.algorithm],
            issuer=config.issuer,
            audience=config.audience,
            options={"require": ["sub", "exp", "iat", "iss", "aud"]},
        )
    except jwt.InvalidTokenError as exc:
        # Expired, wrong signature, wrong audience, malformed -- all the same
        # to a caller, and none of them worth leaking back to the client.
        logger.debug("Rejected token: %s", exc)
        return None

    if payload.get("typ") != ACCESS_TOKEN_TYPE:
        logger.debug("Rejected token with type %r", payload.get("typ"))
        return None

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        return None

    return TokenClaims(
        subject=subject,
        issued_at=datetime.fromtimestamp(payload["iat"], tz=timezone.utc),
        expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
        token_id=str(payload.get("jti", "")),
    )


# --------------------------------------------------------------------------
# Anonymous contributors
# --------------------------------------------------------------------------
def fingerprint(value: str, *, secret: str) -> str:
    """Keyed, truncated hash for identifiers we must group by but never store raw.

    Used for anonymous client tokens and IP addresses: reviewers can see that two
    proposals came from the same browser without the server keeping the address.
    """
    return hmac.new(secret.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()[:16]
