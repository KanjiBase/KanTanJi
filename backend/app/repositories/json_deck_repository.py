"""Deck repository backed by the JSON files in ``data/decks``.

Each ``<deck_id>.json`` file holds a list of entries shaped like::

    {"kanji": "一", "kunyomi": "ひと・つ, ひと～", "onyomi": "イチ",
     "vocab": [{"tango": "一<いち>", "imi": "jedna"}]}
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from app.models.deck import Deck, DeckMeta, KanjiEntry, VocabItem
from app.services.furigana import parse_tango, reading_of, surface_of

logger = logging.getLogger(__name__)


def _split_readings(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _title_from_id(deck_id: str) -> str:
    return deck_id.replace("_", " ").replace("-", "–")


class JsonDeckRepository:
    """Reads decks from disk once and keeps them in memory."""

    def __init__(self, decks_dir: Path) -> None:
        self._decks_dir = decks_dir
        self._decks: dict[str, Deck] | None = None

    # -- loading ---------------------------------------------------------
    def _ensure_loaded(self) -> dict[str, Deck]:
        if self._decks is None:
            self._decks = self._load_all()
        return self._decks

    def reload(self) -> None:
        self._decks = None

    def _load_all(self) -> dict[str, Deck]:
        decks: dict[str, Deck] = {}
        if not self._decks_dir.is_dir():
            logger.warning("Deck directory %s does not exist", self._decks_dir)
            return decks

        for path in sorted(self._decks_dir.glob("*.json")):
            try:
                decks[path.stem] = self._parse_deck(path)
            except (OSError, ValueError) as exc:
                logger.error("Skipping deck %s: %s", path.name, exc)
        logger.info("Loaded %d deck(s) from %s", len(decks), self._decks_dir)
        return decks

    def _parse_deck(self, path: Path) -> Deck:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("deck file must contain a list of kanji entries")

        deck_id = path.stem
        entries: list[KanjiEntry] = []
        for entry_index, raw_entry in enumerate(raw):
            kanji = raw_entry.get("kanji", "")
            vocab: list[VocabItem] = []
            for vocab_index, raw_vocab in enumerate(raw_entry.get("vocab", [])):
                tango = (raw_vocab.get("tango") or "").strip()
                imi = (raw_vocab.get("imi") or "").strip()
                if not tango or not imi:
                    continue
                segments = parse_tango(tango)
                vocab.append(
                    VocabItem(
                        id=f"{deck_id}:{entry_index}:{vocab_index}",
                        deck_id=deck_id,
                        kanji=kanji,
                        tango_raw=tango,
                        surface=surface_of(segments),
                        reading=reading_of(segments),
                        segments=segments,
                        imi=imi,
                    )
                )
            entries.append(
                KanjiEntry(
                    kanji=kanji,
                    kunyomi=_split_readings(raw_entry.get("kunyomi")),
                    onyomi=_split_readings(raw_entry.get("onyomi")),
                    vocab=vocab,
                )
            )
        return Deck(id=deck_id, title=_title_from_id(deck_id), entries=entries)

    # -- DeckRepository --------------------------------------------------
    def list_decks(self) -> list[DeckMeta]:
        return [deck.meta for deck in self._ensure_loaded().values()]

    def get_deck(self, deck_id: str) -> Deck | None:
        return self._ensure_loaded().get(deck_id)
