"""Garden repository backed by a single JSON file (mock database)."""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

from app.models.garden import Garden

logger = logging.getLogger(__name__)


class JsonGardenRepository:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._gardens: dict[str, Garden] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            logger.info("No garden store at %s, starting empty", self._path)
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Could not read garden store %s: %s", self._path, exc)
            return
        for item in raw:
            try:
                garden = Garden.model_validate(item)
            except ValueError as exc:
                logger.error("Skipping malformed garden record: %s", exc)
                continue
            self._gardens[garden.user_id] = garden

    def _flush(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = [garden.model_dump(mode="json") for garden in self._gardens.values()]
        tmp_path = self._path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, self._path)

    def get(self, user_id: str) -> Garden | None:
        return self._gardens.get(user_id)

    def save(self, garden: Garden) -> Garden:
        with self._lock:
            garden.touch()
            self._gardens[garden.user_id] = garden
            self._flush()
        return garden
