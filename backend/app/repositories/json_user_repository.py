"""User repository backed by a single JSON file (mock database).

Writes are guarded by a lock and done atomically via a temp file, which is good
enough for a single-process development/demo deployment.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.models.user import UserRecord

logger = logging.getLogger(__name__)


class JsonUserRepository:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._users: dict[str, UserRecord] = {}
        self._load()

    # -- persistence -----------------------------------------------------
    def _load(self) -> None:
        if not self._path.exists():
            logger.info("No user store at %s, starting empty", self._path)
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Could not read user store %s: %s", self._path, exc)
            return
        for item in raw:
            try:
                record = UserRecord.model_validate(item)
            except ValueError as exc:
                logger.error("Skipping malformed user record: %s", exc)
                continue
            self._users[record.id] = record

    def _flush(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = [record.model_dump(mode="json") for record in self._users.values()]
        tmp_path = self._path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, self._path)

    # -- UserRepository --------------------------------------------------
    def get_by_id(self, user_id: str) -> UserRecord | None:
        return self._users.get(user_id)

    def get_by_username(self, username: str) -> UserRecord | None:
        needle = username.strip().lower()
        return next((u for u in self._users.values() if u.username.lower() == needle), None)

    def create(self, record: UserRecord) -> UserRecord:
        with self._lock:
            if self.get_by_username(record.username) is not None:
                raise ValueError(f"username '{record.username}' is already taken")
            self._users[record.id] = record
            self._flush()
        return record

    # -- helpers ---------------------------------------------------------
    @staticmethod
    def new_record(username: str, display_name: str, password_hash: str) -> UserRecord:
        return UserRecord(
            id=str(uuid.uuid4()),
            username=username,
            display_name=display_name,
            created_at=datetime.now(timezone.utc),
            password_hash=password_hash,
        )
