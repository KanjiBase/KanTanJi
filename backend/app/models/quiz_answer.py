"""What answers a question takes besides its model answer."""

from __future__ import annotations

from dataclasses import dataclass

from app.services.kana import optional_forms


@dataclass(frozen=True)
class AcceptedAnswer:
    text: str
    is_pattern: bool = False


@dataclass(frozen=True)
class WordReading:
    """One way a written word is read, and what it means read that way.

    十分 is two words: じゅっぷん, "ten minutes", and じゅうぶん, "enough". The
    word → reading exercise shows only 十分, so either reading is right.
    """

    #: As the deck has it, optional part and all: ``(お)みず``.
    reading: str
    meaning: str

    @property
    def forms(self) -> list[str]:
        """The ways it is typed: ``(お)みず`` both with the お and without."""
        return optional_forms(self.reading)
