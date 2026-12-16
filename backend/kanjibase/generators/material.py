"""Choosing what goes into a generated pack, with which options.

Every generator works on a :class:`Material` — kanji in study order, each with
its words — built here from a content snapshot and :class:`GenerateOptions`.
This is where the old generator's rules live:

* a pack is in one language: an entry without a meaning in it is not in the pack
  (nor is an ordering without a name, or an asset without a title), and no text
  is borrowed from another language — a note or example translation missing in
  it is left out;
* kanji with ``significance > 0`` (``kanji-``) are skipped;
* a word's importance = manual dashes + automatic level from lesson order
  (port of ``DataSet.adjust_vocabulary_significance``):

  - 0 — every kanji in the word is already learned at this point,
  - 1 — some kanji comes later in the same lesson,
  - 2 — some kanji comes in a later lesson or is not in the course at all.

* only assets with a redistributable licence are included.
"""

from __future__ import annotations

import enum
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from kanjibase.domain import furigana
from kanjibase.domain.documents import KANA_LABEL, REDISTRIBUTABLE, EntityType, License
from kanjibase.domain.state import ContentState, Item


class Format(str, enum.Enum):
    anki = "anki"
    pdf = "pdf"
    html = "html"
    json = "json"  # the mobile app's deck format
    lively = "lively"  # LivelyKanji wallpaper app


class FuriganaMode(str, enum.Enum):
    show = "show"
    hide = "hide"  # reveal on tap (screen formats); omitted on paper
    none = "none"


class KanaPlacement(str, enum.Enum):
    """Where words written without kanji go."""

    anchored = "anchored"  # under their anchor kanji; unanchored words are left out
    first = "first"  # every such word, in one block before the kanji
    last = "last"  # every such word, in one block after the kanji


class Selection(BaseModel):
    """Which kanji: a whole collection, some of its lessons, or a hand-picked list."""

    collection_id: str | None = None
    lesson_keys: list[str] | None = None
    kanji: list[str] | None = Field(None, description="Characters, in the order to study them.")

    @model_validator(mode="after")
    def _one_source(self) -> Selection:
        if not self.collection_id and not self.kanji:
            raise ValueError("Choose a collection or list some kanji.")
        return self


class GenerateOptions(BaseModel):
    format: Format
    selection: Selection
    language: str = "cs"
    furigana: FuriganaMode = FuriganaMode.hide
    #: Highest word importance to include: 0 = only words learnable right away.
    max_significance: int = Field(2, ge=0, le=9)
    kana: KanaPlacement = KanaPlacement.anchored
    include_kanji: bool = True
    include_vocab: bool = True
    include_examples: bool = True
    include_notes: bool = True
    include_assets: bool = False
    #: Anki only: kanji → meaning and meaning → kanji (and the same for words).
    reverse_cards: bool = True
    stroke_order: bool = True
    #: PDF/HTML only.
    columns: Literal[1, 2] = 1
    title: str | None = None

    def cache_key(self, revision_id: int) -> str:
        raw = json.dumps({"o": self.model_dump(mode="json"), "r": revision_id}, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class WordEntry:
    item: Item
    significance: int
    #: Why it got its automatic level, for the PDF's "later" bands.
    reasons: list[str] = field(default_factory=list)

    @property
    def data(self) -> dict[str, Any]:
        return self.item.data


@dataclass
class KanjiEntry:
    item: Item
    lesson: str | None
    words: list[WordEntry]
    assets: list[Item] = field(default_factory=list)
    #: Not a kanji: the block of words written without kanji.
    kana_block: bool = False

    @property
    def data(self) -> dict[str, Any]:
        return self.item.data

    @property
    def char(self) -> str:
        return self.item.data["char"]


@dataclass
class Material:
    title: str
    options: GenerateOptions
    kanji: list[KanjiEntry]
    #: Characters asked for but not found (reported in the job result).
    missing: list[str] = field(default_factory=list)

    @property
    def real_kanji(self) -> list[KanjiEntry]:
        """``kanji`` without the kana block, for anything that counts kanji."""
        return [entry for entry in self.kanji if not entry.kana_block]

    def meaning(self, data: dict[str, Any]) -> str:
        return (data.get("meaning") or {}).get(self.options.language, "")


def _has_meaning(item: Item, language: str | None) -> bool:
    """In the pack's language; ``None``: in any language."""
    meanings = item.data.get("meaning") or {}
    return bool(meanings.get(language) if language else any(meanings.values()))


def _texts_only(item: Item) -> Item:
    """``item`` without notes that have no text in the state's language."""
    notes = item.data.get("notes")
    if not notes or all(note.get("text") for note in notes):
        return item
    return Item(item.id, item.type, {**item.data, "notes": [note for note in notes if note.get("text")]})


def _ordered_kanji(
    state: ContentState, selection: Selection, language: str | None
) -> tuple[str, list[tuple[str, str | None]], dict[str, int]]:
    """(title, [(char, lesson name)], char -> lesson index) for the selection."""
    if selection.kanji:
        chars = list(dict.fromkeys(c for c in selection.kanji if c.strip()))
        return "".join(chars[:12]), [(c, None) for c in chars], {c: 0 for c in chars}

    collection = state.get(selection.collection_id or "")
    if collection is None or collection.type is not EntityType.collection:
        raise ValueError("Collection not found.")
    lessons = sorted(collection.data.get("lessons", []), key=lambda lesson: lesson.get("order", 0))
    lesson_index: dict[str, int] = {}
    for index, lesson in enumerate(lessons):
        for char in lesson.get("kanji", []):
            lesson_index.setdefault(char, index)
    chosen = lessons
    if selection.lesson_keys:
        wanted = set(selection.lesson_keys)
        chosen = [lesson for lesson in lessons if lesson["key"] in wanted]
    ordered = []
    seen: set[str] = set()
    for lesson in chosen:
        for char in lesson.get("kanji", []):
            if char not in seen:
                seen.add(char)
                ordered.append((char, lesson.get("name") or None))
    title = collection.data.get("name", "")
    if language and not title:
        raise ValueError(f"This ordering has no name in {language} yet, so it has no pack in that language.")
    if selection.lesson_keys and len(chosen) == 1 and chosen[0].get("name"):
        title = f"{title} – {chosen[0]['name']}"
    return title, ordered, lesson_index


def auto_significance(tango: str, own_char: str, order: dict[str, int], lesson_index: dict[str, int]) -> tuple[int, list[str]]:
    level, reasons = 0, []
    own_position = order.get(own_char, 0)
    for char in furigana.kanji_in(furigana.strip(tango)):
        if char == own_char:
            continue
        position = order.get(char)
        if position is None:
            level = max(level, 2)
            reasons.append(f"{char} not in this ordering")
        elif position > own_position:
            if lesson_index.get(char, 0) > lesson_index.get(own_char, 0):
                level = max(level, 2)
                reasons.append(f"{char} in a later section")
            else:
                level = max(level, 1)
                reasons.append(f"{char} later in this section")
    return level, reasons


def _kana_block(state: ContentState, options: GenerateOptions, language: str | None) -> KanjiEntry | None:
    """Every word written without kanji; there is no kanji to be early or late against."""
    words = [
        WordEntry(_texts_only(word), word.data.get("significance", 0))
        for word in state.kana_words
        if word.data.get("significance", 0) <= options.max_significance and (not language or _has_meaning(word, language))
    ]
    if not words:
        return None
    return KanjiEntry(Item("kana", EntityType.kanji, {"char": KANA_LABEL}), None, words, kana_block=True)


def build_material(state: ContentState, options: GenerateOptions, *, every_language: bool = False) -> Material:
    """The pack's content in ``options.language``; ``state`` must hold that
    language's texts. ``every_language``: keep every entry that has a meaning in
    any language (the KanTanJi library, which carries all of them)."""
    language = None if every_language else options.language
    if language and state.language not in (None, language):
        raise ValueError(f"The content was loaded in {state.language}, not {language}.")
    title, ordered, lesson_index = _ordered_kanji(state, options.selection, language)
    # Study order across the whole course, so later lessons count as "later".
    order: dict[str, int] = {}
    if options.selection.collection_id:
        collection = state.get(options.selection.collection_id)
        for lesson in sorted(collection.data.get("lessons", []), key=lambda lesson: lesson.get("order", 0)):  # type: ignore[union-attr]
            for char in lesson.get("kanji", []):
                order.setdefault(char, len(order))
    else:
        order = {char: i for i, (char, _) in enumerate(ordered)}

    assets_by_entity: dict[str, list[Item]] = {}
    if options.include_assets:
        for asset in state.assets:
            if License(asset.data.get("license", "unknown")) in REDISTRIBUTABLE and (not language or asset.data.get("title")):
                for link in asset.data.get("links", []):
                    assets_by_entity.setdefault(link["entity_id"], []).append(asset)

    in_block = options.kana is not KanaPlacement.anchored
    entries: list[KanjiEntry] = []
    missing: list[str] = []
    for char, lesson in ordered:
        kanji = state.kanji_by_char.get(char)
        if kanji is None:
            missing.append(char)
            continue
        if kanji.data.get("significance", 0) > 0 or not _has_meaning(kanji, language):
            continue
        words = []
        if options.include_vocab:
            for word in state.vocab_by_kanji.get(char, []):
                if (in_block and not word.data.get("kanji")) or (language and not _has_meaning(word, language)):
                    continue
                level, reasons = auto_significance(word.data["tango"], char, order, lesson_index)
                total = level + word.data.get("significance", 0)
                if total <= options.max_significance:
                    words.append(WordEntry(_texts_only(word), total, reasons))
        entries.append(KanjiEntry(_texts_only(kanji), lesson, words, assets_by_entity.get(kanji.id, [])))
    if in_block and options.include_vocab:
        block = _kana_block(state, options, language)
        if block is not None:
            entries.insert(0 if options.kana is KanaPlacement.first else len(entries), block)
    return Material(options.title or title, options, entries, missing)
