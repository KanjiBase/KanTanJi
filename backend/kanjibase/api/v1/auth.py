"""Sign-in and account management."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from kanjibase.api.deps import AdminDep, AuthServiceDep, CurrentUserDep, SessionDep, SettingsDep
from kanjibase.core.errors import Forbidden, NotFound
from kanjibase.db.models import User, UserRole
from kanjibase.repositories import UserRepository

router = APIRouter(prefix="/auth", tags=["auth"])
users_router = APIRouter(prefix="/users", tags=["users"])


class UserOut(BaseModel):
    id: str
    username: str
    display_name: str
    email: str | None
    role: UserRole
    active: bool

    @classmethod
    def of(cls, user: User) -> UserOut:
        return cls(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            email=user.email,
            role=user.role,
            active=user.active,
        )


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class LoginIn(BaseModel):
    username: str
    password: str


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=256)
    display_name: str = ""
    email: str | None = None


@router.post("/login")
async def login(body: LoginIn, auth: AuthServiceDep) -> TokenOut:
    user = await auth.login(body.username, body.password)
    return TokenOut(access_token=auth.token_for(user), user=UserOut.of(user))


@router.post("/register", status_code=201)
async def register(body: RegisterIn, auth: AuthServiceDep, settings: SettingsDep) -> TokenOut:
    if not settings.open_registration:
        raise Forbidden("Registration is closed — ask an administrator for an account.")
    user = await auth.create_user(
        username=body.username, password=body.password, display_name=body.display_name, email=body.email
    )
    return TokenOut(access_token=auth.token_for(user), user=UserOut.of(user))


@router.get("/me")
async def me(user: CurrentUserDep) -> UserOut:
    return UserOut.of(user)


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=256)


@router.post("/password", status_code=204)
async def change_password(body: PasswordIn, user: CurrentUserDep, auth: AuthServiceDep) -> None:
    await auth.change_password(user, body.current_password, body.new_password)


class UserCreateIn(RegisterIn):
    role: UserRole = UserRole.contributor


class UserPatchIn(BaseModel):
    role: UserRole | None = None
    active: bool | None = None
    display_name: str | None = None
    #: Admin reset; the person signs in with it and can change it themselves.
    password: str | None = Field(default=None, min_length=8, max_length=256)


@users_router.get("")
async def list_users(_: AdminDep, session: SessionDep) -> list[UserOut]:
    return [UserOut.of(u) for u in await UserRepository(session).list()]


@users_router.post("", status_code=201)
async def create_user(body: UserCreateIn, _: AdminDep, auth: AuthServiceDep) -> UserOut:
    user = await auth.create_user(
        username=body.username,
        password=body.password,
        display_name=body.display_name,
        email=body.email,
        role=body.role,
    )
    return UserOut.of(user)


@users_router.patch("/{user_id}")
async def update_user(
    user_id: str, body: UserPatchIn, admin: AdminDep, session: SessionDep, auth: AuthServiceDep
) -> UserOut:
    user = await UserRepository(session).get(user_id)
    if user is None:
        raise NotFound("User not found.")
    if user.id == admin.id and (body.role not in (None, UserRole.admin) or body.active is False):
        raise Forbidden("You cannot demote or deactivate yourself.")
    if body.role is not None:
        user.role = body.role
    if body.active is not None:
        user.active = body.active
    if body.display_name:
        user.display_name = body.display_name
    if body.password:
        auth.set_password(user, body.password)
    return UserOut.of(user)
