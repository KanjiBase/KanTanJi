"""A game's own save for an account: a JSON object the server never reads.

It holds what only the game cares about (stars, maps opened, settings);
anything that costs bamboo lives in the shop, where the server keeps it.
Each write names the version it was based on, so two devices cannot
silently overwrite each other: the second is refused with what is stored,
and the game merges.

Only a known game (one with a catalogue, ``game_catalogs``) has a save, so
the app's own sign-in cannot make a row for every name it cares to send.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from app.models.user import User
from app.repositories.game_save_repository import GameSaveRepository
from app.schemas.game_shop import GameSaved, GameSaveView

MAX_BYTES = 32 * 1024


class SaveConflict(Exception):
    """The save changed since the game read it."""

    def __init__(self, stored: GameSaveView) -> None:
        super().__init__("The save changed since it was read. Merge with this one and save again.")
        self.stored = stored


class SaveTooLarge(Exception):
    pass


class UnknownGame(Exception):
    pass


def size_of(data: dict) -> int:
    return len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


class GameSaves:
    def __init__(self, saves: GameSaveRepository, games: frozenset[str]) -> None:
        self._saves = saves
        self._games = games

    async def get(self, user: User, app: str) -> GameSaveView:
        self._known(app)
        stored = await self._saves.get(user.id, app)
        if stored is None:
            return GameSaveView(version=0, data={}, updated_at=None)
        return GameSaveView(version=stored.version, data=stored.data, updated_at=stored.updated_at)

    async def put(
        self, user: User, app: str, *, version: int, data: dict, now: datetime | None = None
    ) -> GameSaved:
        self._known(app)
        if size_of(data) > MAX_BYTES:
            raise SaveTooLarge(f"A save is at most {MAX_BYTES // 1024} KB.")
        await self._saves.lock_owner(user.id)
        current = await self.get(user, app)
        if version != current.version:
            raise SaveConflict(current)
        stored = await self._saves.put(
            user.id, app, version=current.version + 1, data=data, at=now or datetime.now(timezone.utc)
        )
        return GameSaved(version=stored.version, updated_at=stored.updated_at)

    def _known(self, app: str) -> None:
        if app not in self._games:
            raise UnknownGame("There is no such game.")
