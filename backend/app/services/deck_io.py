"""Import and export of decks in the project's JSON format.

Used for personal decks — a learner's own import, and export of any deck.
The shared library does not use it: it is synced from KanjiBase. The format::

    [
      {
        "kanji": "一",
        "kunyomi": "ひと・つ, ひと～",
        "onyomi": "イチ",
        "imi": "jedna",
        "vocab": [{"tango": "一<いち>", "imi": "jedna"}]
      },
      {"kanji": "", "vocab": [{"tango": "あっさり", "imi": "lehce"}]}
    ]

An entry whose ``kanji`` is empty (or ``かな``, as KanjiBase names its block
of kana words) is the deck's **kana section**: the words written without
kanji. At most one per deck.

Because the original ``tango`` markup is stored verbatim, export is lossless:
importing an exported deck reproduces the same rows.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import unicodedata

from app.models.deck import Deck
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services.kana import contains_kanji

#: How the kana section is named inside a parsed deck. KanjiBase's kana block
#: is exported under this name too, so its documents import as they are.
KANA_SECTION = "かな"


class DeckDocumentError(ValueError):
    """The JSON is not a deck this app can import."""


@dataclass
class ParsedVocab:
    tango_raw: str
    surface: str
    reading: str
    imi: str
    segments: list[dict[str, Any]]
    # --- a word copied from the library (KanjiBase) at import ---
    kb_entity_id: str | None = None
    meanings: dict[str, str] = field(default_factory=dict)
    labels: list[str] = field(default_factory=list)


@dataclass
class ParsedKanji:
    character: str
    kunyomi: list[str] = field(default_factory=list)
    onyomi: list[str] = field(default_factory=list)
    vocab: list[ParsedVocab] = field(default_factory=list)
    #: The kanji's meaning, when the document gives one: per language, or as
    #: one ``imi`` in the library's primary language.
    meanings: dict[str, str] = field(default_factory=dict)
    imi: str = ""
    #: The kana section: words written without kanji. ``character`` is then
    #: ``KANA_SECTION``, which is never stored as a kanji.
    kana: bool = False
    #: The importer chose KanjiBase's readings / meaning for this kanji over
    #: the document's: the deck then keeps none of its own, and follows the
    #: library (``library_match``).
    library_readings: bool = False
    library_meaning: bool = False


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


def _meanings(value: Any) -> dict[str, str]:
    """A ``{"cs": ..., "en": ...}`` object, keeping only non-empty strings."""
    if not isinstance(value, dict):
        return {}
    return {str(key): str(text).strip() for key, text in value.items() if str(text or "").strip()}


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
        character = str(item.get("kanji") or "").strip()
        kana = character in ("", KANA_SECTION)
        if kana:
            character = KANA_SECTION
        elif not is_kanji_character(character):
            raise DeckDocumentError(
                f"Entry {index}: '{character}' is not a kanji. Leave 'kanji' empty for words "
                "written without kanji."
            )
        if character in seen:
            raise DeckDocumentError(
                "There is more than one section of words without kanji."
                if kana
                else f"Kanji '{character}' appears more than once."
            )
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
            if kana and contains_kanji(surface_of(segments)):
                raise DeckDocumentError(
                    f"'{surface_of(segments)}' is written with kanji, so it belongs under one of "
                    "them, not among the words without kanji."
                )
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
                kunyomi=[] if kana else _split_readings(item.get("kunyomi")),
                onyomi=[] if kana else _split_readings(item.get("onyomi")),
                vocab=vocab,
                kana=kana,
                meanings={} if kana else _meanings(item.get("meanings")),
                imi="" if kana else str(item.get("imi") or "").strip(),
            )
        )

    parsed = ParsedDeck(slug=slug, title=title or title_from_slug(slug), entries=entries)
    if parsed.vocab_count == 0:
        raise DeckDocumentError("The deck contains no usable vocabulary.")
    return parsed


def parsed_to_document(parsed: ParsedDeck, *, language: str) -> list[dict[str, Any]]:
    """A parsed deck as a clean document, for the import page to edit.

    The same format the import takes, with every field in one shape: readings
    as lists, the kanji's meaning in ``language`` as ``imi`` (``meanings`` kept
    when the file gave them per language), the kana section as ``""``, and only
    the words that will actually be imported.
    """
    document: list[dict[str, Any]] = []
    for entry in parsed.entries:
        vocab = [{"tango": item.tango_raw, "imi": item.imi} for item in entry.vocab]
        if entry.kana:
            document.append({"kanji": "", "vocab": vocab})
            continue
        imi = entry.meanings.get(language) or entry.imi or next(iter(entry.meanings.values()), "")
        document.append(
            {
                "kanji": entry.character,
                "onyomi": list(entry.onyomi),
                "kunyomi": list(entry.kunyomi),
                "imi": imi,
                **({"meanings": dict(entry.meanings)} if entry.meanings else {}),
                "vocab": vocab,
            }
        )
    return document


def is_kanji_character(value: str) -> bool:
    """One character that can be a deck's kanji: an ideograph, not kana or Latin.

    Wider than ``kana.is_kanji``, whose ranges miss rarer kanji (𠮟): a file may
    teach any of them.
    """
    if len(value) != 1:
        return False
    code = ord(value)
    if 0x3040 <= code <= 0x30FF or 0x31F0 <= code <= 0x31FF or 0xFF66 <= code <= 0xFF9F:
        return False  # kana
    return unicodedata.category(value) == "Lo"


def deck_to_document(deck: Deck) -> list[dict[str, Any]]:
    """Serialise a deck back into the on-disk JSON format.

    The kana section is written with an empty ``kanji``.
    """
    return [
        {
            "kanji": "" if entry.kana else entry.kanji,
            "kunyomi": _join_readings(entry.kunyomi),
            "onyomi": _join_readings(entry.onyomi),
            **({"meanings": dict(entry.meanings)} if entry.meanings else {}),
            "vocab": [{"tango": item.tango_raw, "imi": item.imi} for item in entry.vocab],
        }
        for entry in deck.entries
    ]


def deck_to_json(deck: Deck, *, indent: int | None = 2) -> str:
    return json.dumps(deck_to_document(deck), ensure_ascii=False, indent=indent)
