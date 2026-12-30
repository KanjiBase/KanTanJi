"""A word or kanji a learner starred, in whichever deck they met it."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class Favourite(BaseModel):
    item: str
    #: ``False``: the star was taken off, which other devices have to hear too.
    starred: bool
    changed_at: datetime
