"""Storage interfaces.

Services depend on these protocols only, so the JSON-backed mock implementations
can later be replaced by SQL/NoSQL ones without touching business logic.
"""

from __future__ import annotations

from typing import Protocol

from app.models.deck import Deck, DeckMeta
from app.models.garden import Garden
from app.models.user import UserRecord


class DeckRepository(Protocol):
    def list_decks(self) -> list[DeckMeta]: ...

    def get_deck(self, deck_id: str) -> Deck | None: ...


class UserRepository(Protocol):
    def get_by_id(self, user_id: str) -> UserRecord | None: ...

    def get_by_username(self, username: str) -> UserRecord | None: ...

    def create(self, record: UserRecord) -> UserRecord: ...


class GardenRepository(Protocol):
    def get(self, user_id: str) -> Garden | None: ...

    def save(self, garden: Garden) -> Garden: ...
