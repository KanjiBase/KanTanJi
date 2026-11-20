"""Word tags in groups, and what choosing some of them lets through.

A word's tags (``VocabItem.labels``) are KanjiBase's grammar labels, its
source tags (``genki:L03``, ``jlpt:N5``, ``wk:12``), and any free tag — a
deck's own or one typed in KanjiBase. Each tag belongs to one group:

* ``genki`` / ``jlpt`` / ``wk`` — a source tag, by its prefix;
* ``type`` — one of KanjiBase's nine grammar labels;
* ``other`` — anything else.

Choosing tags narrows a practice session group by group: within one group a
word needs **any** of the chosen tags, across groups **all** of the groups.
So "Genki lesson 3" + "godan" is the godan verbs of lesson 3, and "Genki
lesson 3" + "Genki lesson 4" is both lessons.

Mirrored by ``tagGroup`` / ``matchesTags`` in ``frontend/src/lib/tags.ts``;
``data/tag-filter-fixtures.json`` holds both to the same answers.
"""

from __future__ import annotations

from collections.abc import Iterable

#: KanjiBase's grammar labels (``VOCAB_LABELS`` there). Fixed in KanjiBase's
#: code too, so they only change with it.
GRAMMAR_LABELS: frozenset[str] = frozenset(
    {"ichidan", "godan", "tadoushi", "jidoushi", "suru", "i", "na", "fukisokuna", "meishi"}
)

#: KanjiBase's managed namespaces (``domain.tagging.NAMESPACES``).
SOURCE_NAMESPACES: tuple[str, ...] = ("genki", "jlpt", "wk")


def tag_group(tag: str) -> str:
    """The group a tag counts in: a source namespace, ``type`` or ``other``."""
    namespace, sep, _ = tag.partition(":")
    if sep and namespace in SOURCE_NAMESPACES:
        return namespace
    if tag in GRAMMAR_LABELS:
        return "type"
    return "other"


def matches_tags(word_tags: Iterable[str], chosen: Iterable[str] | None) -> bool:
    """Whether a word with these tags is in, given the chosen ones.

    Nothing chosen lets every word in. Otherwise, for each group a chosen tag
    is in, the word needs at least one of that group's chosen tags.
    """
    wanted: dict[str, set[str]] = {}
    for tag in chosen or ():
        wanted.setdefault(tag_group(tag), set()).add(tag)
    if not wanted:
        return True
    have = set(word_tags)
    return all(not group.isdisjoint(have) for group in wanted.values())
