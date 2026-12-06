"""Content-addressed file storage (local directory; an S3 backend can implement
the same three methods)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from kanjibase.core.errors import InvalidData

#: Magic bytes -> MIME type. Uploads are typed by content, never by the
#: client's claim.
_SIGNATURES: list[tuple[bytes, int, str]] = [
    (b"\x89PNG\r\n\x1a\n", 0, "image/png"),
    (b"\xff\xd8\xff", 0, "image/jpeg"),
    (b"GIF87a", 0, "image/gif"),
    (b"GIF89a", 0, "image/gif"),
    (b"WEBP", 8, "image/webp"),
    (b"%PDF-", 0, "application/pdf"),
    (b"ID3", 0, "audio/mpeg"),
    (b"\xff\xfb", 0, "audio/mpeg"),
    (b"OggS", 0, "audio/ogg"),
    (b"WAVE", 8, "audio/wav"),
]


def sniff_mime(raw: bytes) -> str:
    for signature, offset, mime in _SIGNATURES:
        if raw[offset : offset + len(signature)] == signature:
            return mime
    head = raw[:512].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in raw[:2048].lower()):
        return "image/svg+xml"
    raise InvalidData("Unsupported file type. Allowed: PNG, JPEG, GIF, WebP, SVG, PDF, MP3, OGG, WAV.")


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, digest: str) -> Path:
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise InvalidData("Bad file id.")
        return self.root / "files" / digest[:2] / digest

    def put(self, raw: bytes) -> str:
        digest = hashlib.sha256(raw).hexdigest()
        path = self._path(digest)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(raw)
            tmp.replace(path)
        return digest

    def path(self, digest: str) -> Path | None:
        path = self._path(digest)
        return path if path.exists() else None

    def output_path(self, name: str) -> Path:
        """Location for a generated file (jobs)."""
        path = self.root / "builds" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
