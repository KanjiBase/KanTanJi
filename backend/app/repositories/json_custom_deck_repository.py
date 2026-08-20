"""Custom deck repository backed by a single JSON file (mock database)."""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

from app.models.custom_deck import CustomDeck

logger = logging.getLogger(__name__)


class JsonCustomDeckRepository:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._decks: dict[str, CustomDeck] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            logger.info("No custom deck store at %s, starting empty", self._path)
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Could not read custom deck store %s: %s", self._path, exc)
            return
        for item in raw:
            try:
                deck = CustomDeck.model_validate(item)
            except ValueError as exc:
                logger.error("Skipping malformed custom deck: %s", exc)
                continue
            self._decks[deck.id] = deck

    def _flush(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = [deck.model_dump(mode="json") for deck in self._decks.values()]
        tmp_path = self._path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, self._path)

    def get(self, deck_id: str) -> CustomDeck | None:
        return self._decks.get(deck_id)

    def list_for_owner(self, owner_id: str) -> list[CustomDeck]:
        return sorted(
            (deck for deck in self._decks.values() if deck.owner_id == owner_id),
            key=lambda deck: deck.created_at,
        )

    def save(self, deck: CustomDeck) -> CustomDeck:
        with self._lock:
            deck.touch()
            self._decks[deck.id] = deck
            self._flush()
        return deck

    def delete(self, deck_id: str) -> bool:
        with self._lock:
            if self._decks.pop(deck_id, None) is None:
                return False
            self._flush()
        return True
