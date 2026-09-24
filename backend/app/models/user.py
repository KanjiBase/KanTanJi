from __future__ import annotations

import enum
from datetime import datetime

from pydantic import BaseModel


class UserRole(str, enum.Enum):
    student = "student"
    teacher = "teacher"
    admin = "admin"

    @property
    def can_teach(self) -> bool:
        return self in (UserRole.teacher, UserRole.admin)

    @property
    def is_admin(self) -> bool:
        return self is UserRole.admin


class User(BaseModel):
    """A user as exposed to the rest of the application (never the password hash)."""

    id: str
    username: str
    display_name: str
    role: UserRole = UserRole.student
    created_at: datetime

    @property
    def can_teach(self) -> bool:
        return self.role.can_teach
