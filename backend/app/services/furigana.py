"""Parser for the ``tango`` furigana markup used in the deck JSON files.

The source data mixes two notations (and both half- and full-width brackets):

===============================  ==================================================
``一<いち>年<ねん>生<せい>``      base characters followed by their reading
``＜一日＞＜ついたち＞``           an explicit kanji group followed by its reading
===============================  ==================================================

Readings only ever contain kana, so a bracket whose content contains a kanji is
treated as a *base group* rather than as a reading. When a reading follows plain
text, only the trailing run of kanji is annotated -- that keeps ``ローマ法<ほう>``
from putting the reading ``ほう`` on top of ``ローマ法``.
"""

from __future__ import annotations

import re

from app.models.deck import RubySegment

_FULLWIDTH_BRACKETS = str.maketrans({"＜": "<", "＞": ">", "《": "<", "》": ">"})
_BRACKET_RE = re.compile(r"<([^<>]*)>")
_KANJI_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")


def _has_kanji(text: str) -> bool:
    return _KANJI_RE.search(text) is not None


def _split_trailing_kanji(text: str) -> tuple[str, str]:
    """Split ``text`` into (prefix, trailing kanji run).

    ``"ローマ法"`` -> ``("ローマ", "法")``; ``"みの日"`` -> ``("みの", "日")``.
    When the text has no trailing kanji the whole string is treated as the base.
    """
    index = len(text)
    while index > 0 and _KANJI_RE.match(text[index - 1]):
        index -= 1
    if index == len(text):  # no trailing kanji at all
        return "", text
    return text[:index], text[index:]


def parse_tango(raw: str) -> list[RubySegment]:
    """Turn raw ``tango`` markup into ruby segments."""
    text = raw.translate(_FULLWIDTH_BRACKETS)
    segments: list[RubySegment] = []
    pending_base = ""  # explicit kanji group waiting for its reading
    cursor = 0

    def push_plain(value: str) -> None:
        if not value:
            return
        if segments and segments[-1].ruby is None:
            segments[-1].text += value
        else:
            segments.append(RubySegment(text=value))

    for match in _BRACKET_RE.finditer(text):
        plain = text[cursor : match.start()]
        cursor = match.end()
        content = match.group(1)

        if _has_kanji(content):
            # An explicit base group such as ＜一日＞; flush whatever came before.
            push_plain(pending_base + plain)
            pending_base = content
            continue

        base = pending_base + plain
        pending_base = ""
        if not base:
            # A reading with nothing to attach to -- keep it as plain text.
            push_plain(content)
            continue

        prefix, annotated = _split_trailing_kanji(base)
        push_plain(prefix)
        segments.append(RubySegment(text=annotated, ruby=content))

    push_plain(pending_base + text[cursor:])
    return segments


def surface_of(segments: list[RubySegment]) -> str:
    """The word as written, without furigana."""
    return "".join(segment.text for segment in segments)


def reading_of(segments: list[RubySegment]) -> str:
    """The full kana reading of the word."""
    return "".join(segment.ruby or segment.text for segment in segments)
