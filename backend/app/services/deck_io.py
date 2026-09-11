"""Import and export of decks in the project's JSON format.

The on-disk format is the one the deck files ship in::

    [
      {
        "kanji": "一",
        "kunyomi": "ひと・つ, ひと～",
        "onyomi": "イチ",
        "vocab": [{"tango": "一<いち>", "imi": "jedna"}]
      }
    ]

Because the original ``tango`` markup is stored verbatim, export is lossless:
importing an exported deck reproduces the same rows.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.models.deck import Deck
from app.services.furigana import parse_tango, reading_of, surface_of


class DeckDocumentError(ValueError):
    """The JSON is not a deck this app can import."""


@dataclass
class ParsedVocab:
    tango_raw: str
    surface: str
    reading: str
    imi: str
    segments: list[dict[str, Any]]


@dataclass
class ParsedKanji:
    character: str
    kunyomi: list[str] = field(default_factory=list)
    onyomi: list[str] = field(default_factory=list)
    vocab: list[ParsedVocab] = field(default_factory=list)


@dataclass
class ParsedDeck:
    slug: str
    title: str
    entries: list[ParsedKanji]

    @property
    def vocab_count(self) -> int:
        return sum(len(entry.vocab) for entry in self.entries)


def _split_readings(value: Any) -> list[str]:
    """Readings are stored as a comma-separated string in the JSON."""
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part.strip()]


def _join_readings(values: list[str]) -> str:
    return ", ".join(values)


def title_from_slug(slug: str) -> str:
    return slug.replace("_", " ")


# --------------------------------------------------------------------------
# Import
# --------------------------------------------------------------------------
def parse_deck_document(raw: Any, *, slug: str, title: str | None = None) -> ParsedDeck:
    """Validate and normalise a deck document."""
    if not isinstance(raw, list):
        raise DeckDocumentError("A deck must be a JSON array of kanji entries.")
    if not raw:
        raise DeckDocumentError("The deck is empty.")

    entries: list[ParsedKanji] = []
    seen: set[str] = set()

    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise DeckDocumentError(f"Entry {index} is not an object.")
        character = str(item.get("kanji", "")).strip()
        if not character:
            raise DeckDocumentError(f"Entry {index} has no 'kanji'.")
        if character in seen:
            raise DeckDocumentError(f"Kanji '{character}' appears more than once.")
        seen.add(character)

        vocab: list[ParsedVocab] = []
        for raw_vocab in item.get("vocab", []) or []:
            if not isinstance(raw_vocab, dict):
                raise DeckDocumentError(f"A vocab entry of '{character}' is not an object.")
            tango = str(raw_vocab.get("tango", "")).strip()
            imi = str(raw_vocab.get("imi", "")).strip()
            if not tango or not imi:
                continue  # incomplete rows are dropped rather than failing the import
            segments = parse_tango(tango)
            vocab.append(
                ParsedVocab(
                    tango_raw=tango,
                    surface=surface_of(segments),
                    reading=reading_of(segments),
                    imi=imi,
                    segments=[segment.model_dump() for segment in segments],
                )
            )

        entries.append(
            ParsedKanji(
                character=character,
                kunyomi=_split_readings(item.get("kunyomi")),
                onyomi=_split_readings(item.get("onyomi")),
                vocab=vocab,
            )
        )

    parsed = ParsedDeck(slug=slug, title=title or title_from_slug(slug), entries=entries)
    if parsed.vocab_count == 0:
        raise DeckDocumentError("The deck contains no usable vocabulary.")
    return parsed


def parse_deck_file(path: Path) -> ParsedDeck:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DeckDocumentError(f"{path.name} is not valid JSON: {exc}") from exc
    return parse_deck_document(raw, slug=path.stem)


# --------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------
def deck_to_document(deck: Deck) -> list[dict[str, Any]]:
    """Serialise a deck back into the on-disk JSON format."""
    return [
        {
            "kanji": entry.kanji,
            "kunyomi": _join_readings(entry.kunyomi),
            "onyomi": _join_readings(entry.onyomi),
            "vocab": [{"tango": item.tango_raw, "imi": item.imi} for item in entry.vocab],
        }
        for entry in deck.entries
    ]


def deck_to_json(deck: Deck, *, indent: int | None = 2) -> str:
    return json.dumps(deck_to_document(deck), ensure_ascii=False, indent=indent)
