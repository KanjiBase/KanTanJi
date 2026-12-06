"""Source tags on kanji and words: Genki lesson, JLPT level, WaniKani level.

Tags are plain strings in the ``tags`` list of a kanji or word. A few
namespaces are *managed* — filled from reference lists, never typed by hand:

* ``genki:L00`` … ``genki:L23`` — lesson of Genki I (L01–L12) / II (L13–L23);
  L00 is the greetings chapter.
* ``jlpt:N5`` … ``jlpt:N1``
* ``wk:1`` … ``wk:60`` — WaniKani level

Everything else in ``tags`` is a free, manual tag.

Tagging only ever *adds*: :meth:`TagIndex.add_missing` unions the expected
tags into a document, so re-running it is a no-op and manual edits survive.
Managed tags the lists no longer support are only reported
(:meth:`TagIndex.stale`), never removed automatically. A namespace whose list
is not installed is left alone entirely.

Words are looked up by spelling plus hiragana reading (``青い`` + ``あおい``),
so homographs never borrow each other's tags.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from kanjibase.domain import furigana

#: Managed namespaces, in display order.
NAMESPACES: tuple[str, ...] = ("genki", "jlpt", "wk")

_TAG = re.compile(r"^(genki|jlpt|wk):(.+)$")
_DECOR = re.compile(r"[〜～~]")
_NOTE = re.compile(r"\s*[（(][^）)]*[）)]\s*")


def genki_tag(lesson: int) -> str:
    return f"genki:L{lesson:02d}"


def jlpt_tag(level: int) -> str:
    return f"jlpt:N{level}"


def wk_tag(level: int) -> str:
    return f"wk:{level}"


def namespace_of(tag: str) -> str | None:
    match = _TAG.match(tag)
    return match.group(1) if match else None


def is_managed(tag: str) -> bool:
    return namespace_of(tag) is not None


def tag_sort_key(tag: str) -> tuple[int, int, str]:
    """Display order: Genki lessons, JLPT N5 → N1, WaniKani levels, then free tags."""
    namespace = namespace_of(tag)
    if namespace is None:
        return (len(NAMESPACES), 0, tag)
    value = tag.split(":", 1)[1]
    digits = re.sub(r"\D", "", value)
    number = int(digits) if digits else 0
    if namespace == "jlpt":
        number = -number  # N5 (easiest) first
    return (NAMESPACES.index(namespace), number, tag)


def tag_matches(tag: str, wanted: str) -> bool:
    """``wanted`` is a whole tag (``genki:L04``, case-insensitive) or a namespace (``genki``)."""
    tag, wanted = tag.casefold(), wanted.strip().casefold()
    return tag == wanted or (":" not in wanted and tag.startswith(wanted + ":"))


def normalise_tags(tags: Iterable[str]) -> list[str]:
    """Trimmed, without duplicates; managed tags first in a fixed order."""
    seen: dict[str, None] = {}
    for tag in tags:
        text = " ".join(str(tag).split())
        if text:
            seen.setdefault(text, None)
    return sorted(seen, key=tag_sort_key)


# --------------------------------------------------------------------------
# Word keys
# --------------------------------------------------------------------------
def clean_spelling(text: str) -> str:
    """Drop the list notation around a word: ``〜``, ``(…)`` notes, spaces."""
    return _DECOR.sub("", _NOTE.sub("", text)).replace(" ", "").replace("　", "").strip()


def key_of(surface: str, reading: str) -> tuple[str, str]:
    return clean_spelling(surface), furigana.katakana_to_hiragana(clean_spelling(reading))


def word_key(tango: str) -> tuple[str, str]:
    """Lookup key of a stored word (furigana markup)."""
    parsed = furigana.parse(tango)
    return key_of(parsed.surface, parsed.reading or parsed.surface)


def variants(expression: str, reading: str) -> list[tuple[str, str]]:
    """All ``(spelling, reading)`` keys of a list entry.

    Lists write alternatives as ``足; 脚`` / ``いく; ゆく``; every combination is
    returned. Entries spelled in kana alone take their spelling as reading.
    """
    spellings = [s for s in (clean_spelling(p) for p in re.split(r"[;；/／]", expression)) if s]
    readings = [r for r in (clean_spelling(p) for p in re.split(r"[;；/／]", reading or "")) if r]
    out: dict[tuple[str, str], None] = {}
    for spelling in spellings:
        if not furigana.kanji_in(spelling):
            out.setdefault(key_of(spelling, spelling), None)
            continue
        for r in readings:
            if furigana.is_kana(r):
                out.setdefault(key_of(spelling, r), None)
    return list(out)


# --------------------------------------------------------------------------
# Index
# --------------------------------------------------------------------------
@dataclass
class TagIndex:
    """Expected managed tags per kanji and per word key."""

    kanji: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    words: dict[tuple[str, str], set[str]] = field(default_factory=lambda: defaultdict(set))
    #: Namespaces whose list is installed; only those are tagged or reported.
    namespaces: set[str] = field(default_factory=set)
    #: Kanji spelling -> kana spelling of the same word (from genki.csv, which
    #: knows that its やせる is 痩せる): lists that write the word in kana still count.
    aliases: dict[tuple[str, str], set[tuple[str, str]]] = field(default_factory=lambda: defaultdict(set))

    @classmethod
    def from_sources(cls, sources: Iterable[dict[str, Any]]) -> TagIndex:
        """Merge compiled extracts (see :mod:`kanjibase.external.tag_sources`)."""
        index = cls()
        for source in sources:
            index.add_source(source)
        return index

    def add_source(self, source: dict[str, Any]) -> None:
        self.namespaces.add(source["namespace"])
        for char, tags in source.get("kanji", {}).items():
            self.kanji[char].update(tags)
        for surface, reading, tags in source.get("words", []):
            self.words[(surface, reading)].update(tags)
        for surface, reading, kana in source.get("aliases", []):
            self.aliases[(surface, reading)].add((kana, reading))

    def __bool__(self) -> bool:
        return bool(self.namespaces)

    # -- lookups -----------------------------------------------------------
    def for_word(self, tango: str) -> set[str]:
        """Tags of the word with this spelling *and* reading — a spelling alone
        is not enough (時 read じ and 時 read とき are different list entries).

        A word Genki writes in kana but the database in kanji (やせる / 痩せる)
        also takes the kana entry's tags — only from a list that has no entry
        for the kanji spelling, so 描く keeps JLPT's 描く and never gets the
        unrelated kana かく."""
        key = word_key(tango)
        tags = set(self.words.get(key, ()))
        own = {namespace_of(tag) for tag in tags}
        for alias in self.aliases.get(key, ()):
            tags.update(t for t in self.words.get(alias, ()) if namespace_of(t) not in own and namespace_of(t) != "genki")
        return tags

    def expected(self, entity_type: str, data: dict[str, Any]) -> set[str]:
        if entity_type == "kanji":
            return set(self.kanji.get(data["char"], ()))
        if entity_type == "vocab":
            return self.for_word(data["tango"])
        return set()

    def add_missing(self, entity_type: str, data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
        """``data`` with the expected tags added; returns ``(data, added)``.

        Never removes a tag. Returns the same dict when nothing is added.
        """
        if entity_type not in ("kanji", "vocab"):
            return data, []
        have = list(data.get("tags") or [])
        added = sorted(self.expected(entity_type, data) - set(have), key=tag_sort_key)
        if not added:
            return data, []
        return {**data, "tags": normalise_tags([*have, *added])}, added

    def stale(self, entity_type: str, data: dict[str, Any]) -> list[str]:
        """Managed tags of installed namespaces that the lists do not support."""
        if entity_type not in ("kanji", "vocab"):
            return []
        expected = self.expected(entity_type, data)
        return [
            tag
            for tag in data.get("tags") or []
            if namespace_of(tag) in self.namespaces and tag not in expected
        ]
