from __future__ import annotations

from pydantic import BaseModel

from app.models.preference import Preference


class PreferenceListResponse(BaseModel):
    preferences: list[Preference]
