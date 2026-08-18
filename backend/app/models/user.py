from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class User(BaseModel):
    """A user as exposed to the rest of the application (no secrets)."""

    id: str
    username: str
    display_name: str
    created_at: datetime


class UserRecord(User):
    """The stored form, including the password hash. Never leaves the repository layer."""

    password_hash: str

    def to_user(self) -> User:
        return User(
            id=self.id,
            username=self.username,
            display_name=self.display_name,
            created_at=self.created_at,
        )
