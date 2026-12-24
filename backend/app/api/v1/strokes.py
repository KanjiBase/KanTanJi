"""How kanji are written: what the drawing exercise shows and compares with."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.models.strokes import Licence, Strokes
from app.services import stroke_service

router = APIRouter(prefix="/strokes", tags=["strokes"])


# Not async: the data is read from disk the first time, which takes a moment.
@router.get("", response_model=Strokes)
def strokes(characters: Annotated[str, Query(min_length=1, max_length=100)], response: Response) -> Strokes:
    """The strokes of up to 100 characters, written one after another. Public,
    like the kanji themselves."""
    response.headers["Cache-Control"] = "public, max-age=86400"
    return stroke_service.strokes_of(characters)


@router.get("/licence", response_model=Licence)
def licence() -> Licence:
    """The licence the stroke data comes under."""
    return Licence(text=stroke_service.licence())
