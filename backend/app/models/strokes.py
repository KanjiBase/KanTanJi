from __future__ import annotations

from pydantic import BaseModel


class CharacterStrokes(BaseModel):
    """One character in a square of 1024, the y axis pointing up from 124 below
    the baseline, as hanzi-writer has it."""

    #: The outline of each stroke, in the order they are written, as an SVG path.
    strokes: list[str]
    #: The line the brush follows in each.
    medians: list[list[tuple[float, float]]]


class Licence(BaseModel):
    text: str


class Strokes(BaseModel):
    #: Those of the asked-for characters there is data for.
    characters: dict[str, CharacterStrokes]
