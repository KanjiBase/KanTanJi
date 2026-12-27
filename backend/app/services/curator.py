"""The account public classes belong to, and who may act for it.

Public classes, their homework and their tests need an owner like any other,
so they are owned by one system account nobody can sign in as. KanTanJi's
admins look after them in its stead.
"""

from __future__ import annotations

import uuid

from app.models.user import User

CURATOR_ID = uuid.UUID("6b616e74-616e-4a69-8000-637572617472")
#: Wanted; a learner may have taken it first, so it is only the first choice.
CURATOR_USERNAME = "KanTanJi curator"
CURATOR_NAME = "KanTanJi"
#: No password hash matches this, so nobody can sign in as the curator.
NO_PASSWORD = "!"


def acts_for(owner_id: uuid.UUID | str | None, user: User) -> bool:
    """Whether the user may manage what this account owns: their own, and the
    curator's when they are an admin."""
    if owner_id is None:
        return False
    owner = str(owner_id)
    return owner == user.id or (owner == str(CURATOR_ID) and user.role.is_admin)
