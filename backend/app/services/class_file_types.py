"""Which files a class may have, told by their content."""

from __future__ import annotations

import io
import zipfile

from common.storage import sniff_mime

_OFFICE = "application/vnd.openxmlformats-officedocument."
_OFFICE_FOLDERS = {
    "word/": _OFFICE + "wordprocessingml.document",
    "xl/": _OFFICE + "spreadsheetml.sheet",
    "ppt/": _OFFICE + "presentationml.presentation",
}
#: Never served from the app's own address: they can carry scripts.
_REFUSED = {"image/svg+xml"}

ALLOWED = "PDF, PNG, JPEG, GIF, WebP, MP3, M4A, OGG, WAV, Word, Excel and PowerPoint"


def class_file_type(raw: bytes) -> str | None:
    """Its MIME type; ``None`` for what a class may not have."""
    mime = sniff_mime(raw)
    if mime is not None:
        return None if mime in _REFUSED else mime
    # MPEG audio frames without a tag before them, and what phones record.
    if raw[:2] in (b"\xff\xf3", b"\xff\xf2", b"\xff\xfa"):
        return "audio/mpeg"
    if raw[4:11] in (b"ftypM4A", b"ftypM4B"):
        return "audio/mp4"
    return _office_type(raw) if raw[:4] == b"PK\x03\x04" else None


def _office_type(raw: bytes) -> str | None:
    try:
        names = zipfile.ZipFile(io.BytesIO(raw)).namelist()
    except zipfile.BadZipFile:
        return None
    if "[Content_Types].xml" not in names or any(name.lower().endswith("vbaproject.bin") for name in names):
        return None
    return next((mime for folder, mime in _OFFICE_FOLDERS.items() if any(n.startswith(folder) for n in names)), None)


def opens_in_browser(mime: str) -> bool:
    return not mime.startswith(_OFFICE)
