from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.user import User, UserRole

#: Roles anyone may pick when signing up.
SELF_SERVICE_ROLES = (UserRole.student, UserRole.teacher)


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=64)
    role: UserRole = UserRole.student

    @field_validator("role")
    @classmethod
    def reject_self_granted_admin(cls, value: UserRole) -> UserRole:
        # Admin is granted out of band (the CLI), never by asking for it.
        if value not in SELF_SERVICE_ROLES:
            raise ValueError("You cannot register as an administrator.")
        return value


class LoginRequest(BaseModel):
    username: str
    password: str


class UpdateProfileRequest(BaseModel):
    """Change the name shown to other people. The username is immutable."""

    display_name: str = Field(min_length=1, max_length=64)


class DeleteAccountRequest(BaseModel):
    #: The account's password, as confirmation. Required even though the caller
    #: is authenticated: deleting is not reversible.
    password: str


class ChangePasswordRequest(BaseModel):
    #: Required even though the caller is already authenticated: a borrowed
    #: unlocked session should not be enough to lock the owner out.
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UserPublic(BaseModel):
    id: str
    username: str
    display_name: str
    role: UserRole
    created_at: datetime

    @classmethod
    def from_user(cls, user: User) -> "UserPublic":
        return cls(**user.model_dump())


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserPublic
