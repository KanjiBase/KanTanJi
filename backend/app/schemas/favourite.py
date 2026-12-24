from __future__ import annotations

from pydantic import BaseModel

from app.models.favourite import Favourite


class FavouriteListResponse(BaseModel):
    favourites: list[Favourite]
