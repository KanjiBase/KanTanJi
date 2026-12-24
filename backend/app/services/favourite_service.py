"""What a learner starred: the newest change of each item wins."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.models.favourite import Favourite
from app.models.user import User
from app.repositories.favourite_repository import FavouriteRepository

#: Items an account can have a mark on; it bounds what one account can store.
MAX_FAVOURITES = 5000


class FavouriteError(Exception):
    """A star that cannot be stored."""


class FavouriteService:
    def __init__(self, favourites: FavouriteRepository) -> None:
        self._favourites = favourites

    async def list(self, user: User) -> list[Favourite]:
        return await self._favourites.list(uuid.UUID(user.id))

    async def set(self, user: User, item: str, starred: bool, *, changed_at: datetime) -> None:
        """A change older than the stored one is dropped without complaint: it was overtaken."""
        user_id = uuid.UUID(user.id)
        if await self._favourites.count_others(user_id, item) >= MAX_FAVOURITES:
            raise FavouriteError("There are too many favourites on this account to add another.")
        # A device whose clock runs ahead must not win over every later change.
        await self._favourites.set_if_newer(user_id, item, starred, min(changed_at, datetime.now(timezone.utc)))
