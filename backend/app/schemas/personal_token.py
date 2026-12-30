from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.personal_token import PersonalToken, Scope


class PersonalTokenListResponse(BaseModel):
    tokens: list[PersonalToken]


class PersonalTokenCreate(BaseModel):
    #: Asked even though the request is signed in: a session picked up by
    #: someone else must not be enough to mint a key that outlives it.
    password: str = Field(max_length=200)
    name: str = Field(max_length=200)
    app: str = Field(max_length=200)
    scopes: list[Scope] = Field(max_length=10)
    #: ``None``: until revoked.
    days: int | None = None


class PersonalTokenCreated(BaseModel):
    token: PersonalToken
    #: Shown this once; only a hash of it is kept.
    secret: str
