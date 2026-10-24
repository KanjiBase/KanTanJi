"""Furigana markup used by the KanTanJi sheets.

Two notations, mixable within one word, half- or full-width brackets alike:

* per character — ``一<いち>年<ねん>生<せい>``: one character, then its reading;
* group — ``<大人><おとな>``: a whole run of characters, then one reading over it.
  Groups are how the sheets mark readings that do not split per kanji
  (jukujikun such as 大人, 一日 = ついたち).

Unlike the old regex-based renderer, :func:`parse` walks the string and reports
malformed markup instead of silently leaving brackets in the output, so the
checks can point at the exact problem.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

OPEN = "<＜"
CLOSE = ">＞"

_KANJI_RE = re.compile(r"[一-龯㐀-䶿々〆〇]")


@dataclass(frozen=True)
class Segment:
    base: str
    ruby: str | None = None
    #: ``True`` for ``<base><ruby>`` groups.
    group: bool = False


@dataclass
class Parsed:
    segments: list[Segment] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def surface(self) -> str:
        return "".join(s.base for s in self.segments)

    @property
    def reading(self) -> str:
        return "".join(s.ruby if s.ruby is not None else s.base for s in self.segments)

    @property
    def has_group(self) -> bool:
        return any(s.group for s in self.segments)


def is_kanji(char: str) -> bool:
    return bool(_KANJI_RE.fullmatch(char))


def kanji_in(text: str) -> list[str]:
    return _KANJI_RE.findall(text)


def is_hiragana(text: str) -> bool:
    return bool(text) and all("ぁ" <= c <= "ゖ" or c in "ー・ゝゞ" for c in text)


def is_katakana(text: str) -> bool:
    return bool(text) and all("ァ" <= c <= "ヺ" or c in "ー・ヽヾ" for c in text)


def is_kana(text: str) -> bool:
    return bool(text) and all(is_hiragana(c) or is_katakana(c) for c in text)


def katakana_to_hiragana(text: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text)


def hiragana_to_katakana(text: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in text)


def _find_close(text: str, start: int) -> int:
    for index in range(start, len(text)):
        if text[index] in CLOSE:
            return index
        if text[index] in OPEN:
            return -1
    return -1


def parse(text: str) -> Parsed:
    result = Parsed()
    plain: list[str] = []

    def flush() -> None:
        if plain:
            result.segments.append(Segment("".join(plain)))
            plain.clear()

    index = 0
    while index < len(text):
        char = text[index]
        if char in CLOSE:
            result.errors.append(f"Unexpected closing bracket at position {index + 1}.")
            index += 1
            continue
        if char not in OPEN:
            plain.append(char)
            index += 1
            continue

        close = _find_close(text, index + 1)
        if close < 0:
            result.errors.append(f"Bracket opened at position {index + 1} is never closed.")
            plain.append(text[index + 1 :])
            break
        inner = text[index + 1 : close]

        # <base><reading> group: a bracket pair directly followed by another.
        if close + 1 < len(text) and text[close + 1] in OPEN:
            second_close = _find_close(text, close + 2)
            if second_close < 0:
                result.errors.append(f"Bracket opened at position {close + 2} is never closed.")
                plain.append(inner)
                index = close + 1
                continue
            reading = text[close + 2 : second_close]
            flush()
            if not inner or not reading:
                result.errors.append(f"Empty group <{inner}><{reading}>.")
            result.segments.append(Segment(inner, reading or None, group=True))
            index = second_close + 1
            continue

        # Character<reading>: the reading belongs to the previous character.
        if not plain:
            result.errors.append(f"Reading <{inner}> has no character in front of it.")
            index = close + 1
            continue
        base = plain.pop()
        flush()
        if not inner:
            result.errors.append(f"Empty reading after {base}.")
        result.segments.append(Segment(base, inner or None))
        index = close + 1

    flush()
    return result


def strip(text: str) -> str:
    """Surface form: markup removed, readings dropped."""
    return parse(text).surface


def reading(text: str) -> str:
    """Pure kana reading: every annotated character replaced by its reading."""
    return parse(text).reading


def unannotated_kanji(text: str) -> list[str]:
    """Kanji left without a reading — they render as bare kanji in the output."""
    return [c for s in parse(text).segments if s.ruby is None for c in s.base if is_kanji(c)]


def to_html(text: str, *, hidden: bool = False) -> str:
    """Ruby markup. ``hidden`` keeps the space for the reading but hides it (tap to reveal)."""
    style = ' style="visibility:hidden"' if hidden else ""
    parts = []
    for segment in parse(text).segments:
        base = html.escape(segment.base)
        if segment.ruby is None:
            parts.append(base)
        else:
            parts.append(f"<ruby>{base}<rt{style}>{html.escape(segment.ruby)}</rt></ruby>")
    return "".join(parts)


def from_segments(segments: list[Segment]) -> str:
    """Inverse of :func:`parse`; per-character readings use half-width brackets."""
    parts = []
    for segment in segments:
        if segment.ruby is None:
            parts.append(segment.base)
        elif segment.group or len(segment.base) != 1:
            parts.append(f"<{segment.base}><{segment.ruby}>")
        else:
            parts.append(f"{segment.base}<{segment.ruby}>")
    return "".join(parts)
