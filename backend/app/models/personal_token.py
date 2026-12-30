"""A key an outside app acts for its owner with, on the external API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

#: ``practice``: start game sessions, answer, be paid. ``progress:read``: the
#: account's name, wallet and what it knows. ``spend``: buy from the app's own
#: shop and use what was bought.
Scope = Literal["practice", "progress:read", "spend"]
SCOPES: tuple[Scope, ...] = ("practice", "progress:read", "spend")


class PersonalToken(BaseModel):
    id: str
    name: str
    app: str
    scopes: list[Scope]
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
