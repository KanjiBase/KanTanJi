"""KanjiBase's uploaded files and generated packs."""

from __future__ import annotations

from pathlib import Path

from common import storage
from kanjibase.core.errors import InvalidData


def sniff_mime(raw: bytes) -> str:
    mime = storage.sniff_mime(raw)
    if mime is None:
        raise InvalidData("Unsupported file type. Allowed: PNG, JPEG, GIF, WebP, SVG, PDF, MP3, OGG, WAV.")
    return mime


class LocalStorage(storage.LocalStorage):
    def _path(self, digest: str) -> Path:
        try:
            return super()._path(digest)
        except ValueError as exc:
            raise InvalidData(str(exc)) from exc

    def output_path(self, name: str) -> Path:
        """Location for a generated file (jobs)."""
        path = self.root / "builds" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
