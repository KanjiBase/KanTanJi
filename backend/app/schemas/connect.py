"""Connecting an outside game by device code (``docs/ext-api.md``)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.personal_token import Scope


class ConnectStart(BaseModel):
    app: str = Field(pattern=r"^[a-z][a-z0-9-]{1,31}$")
    name: str = Field(min_length=1, max_length=60)
    scopes: list[Scope] = Field(min_length=1, max_length=10)


class ConnectStarted(BaseModel):
    #: The game keeps it to poll with; never shown to the learner.
    device_code: str
    #: What the learner types into KanTanJi: ``XXXX-XXXX``.
    user_code: str
    expires_in: int
    #: Seconds to wait between polls.
    interval: int


class ConnectPoll(BaseModel):
    device_code: str = Field(max_length=100)


class ConnectPolled(BaseModel):
    status: Literal["pending", "approved"]
    #: The token's key, given this once.
    token: str | None = None
    app: str | None = None
    scopes: list[Scope] | None = None


class ConnectPending(BaseModel):
    app: str
    name: str
    scopes: list[Scope]
    expires_at: datetime


class ConnectApproval(BaseModel):
    password: str = Field(max_length=200)
    #: What the game asked for, or less.
    scopes: list[Scope] = Field(max_length=10)
