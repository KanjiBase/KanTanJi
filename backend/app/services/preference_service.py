"""An account's choices in the app: the newest change of each wins."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from app.models.preference import Preference
from app.models.user import User
from app.repositories.preference_repository import PreferenceRepository

#: A few per class, so far more than anybody needs; it bounds what one account can store.
MAX_PREFERENCES = 300


class PreferenceError(Exception):
    """A preference that cannot be stored."""


class PreferenceService:
    def __init__(self, preferences: PreferenceRepository) -> None:
        self._preferences = preferences

    async def list(self, user: User) -> list[Preference]:
        return await self._preferences.list(uuid.UUID(user.id))

    async def set(self, user: User, key: str, value: dict[str, Any], *, changed_at: datetime) -> None:
        """``value`` as ``check_preference`` returned it. A change older than the
        stored one is dropped without complaint: it was simply overtaken."""
        user_id = uuid.UUID(user.id)
        if await self._preferences.count_others(user_id, key) >= MAX_PREFERENCES:
            raise PreferenceError("Too many preferences are stored for this account.")
        # A device whose clock runs ahead must not win over every later change.
        changed_at = min(changed_at, datetime.now(timezone.utc))
        await self._preferences.set_if_newer(user_id, key, value, changed_at)
