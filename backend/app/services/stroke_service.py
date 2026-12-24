"""How kanji are written, out of KanjiBase's reference data (hanzi-writer-data-ja)."""

from __future__ import annotations

from collections.abc import Iterable

from app.models.strokes import CharacterStrokes, Strokes
from kanjibase.core.config import get_settings
from kanjibase.external.reference import STROKES_FILE, load_strokes

_LICENCE = "licenses/APL-hanzi-writer-data-ja/english/ARPHICPL.TXT"


def strokes_of(characters: Iterable[str]) -> Strokes:
    known = load_strokes(get_settings().data_dir)
    return Strokes(
        characters={char: CharacterStrokes.model_validate(known[char]) for char in dict.fromkeys(characters) if char in known}
    )


def licence() -> str:
    """The Arphic Public License, which has to go wherever the data goes."""
    path = (get_settings().data_dir / "external" / STROKES_FILE).parent / _LICENCE
    return path.read_text(encoding="utf-8", errors="replace")
