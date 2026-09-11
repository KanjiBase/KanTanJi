from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class User(BaseModel):
    """A user as exposed to the rest of the application (never the password hash)."""

    id: str
    username: str
    display_name: str
    created_at: datetime
