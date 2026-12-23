"""Which files a class may have, told by their content."""

from __future__ import annotations

import io
import zipfile
import zlib
from xml.etree import ElementTree

from common.storage import sniff_mime

_OFFICE = "application/vnd.openxmlformats-officedocument."
#: The names a browser or a system may open them by. A name says nothing about
#: a file, but the program it opens in goes by it.
_NAMES = {
    "application/pdf": (".pdf",),
    "image/png": (".png",),
    "image/jpeg": (".jpg", ".jpeg"),
    "image/gif": (".gif",),
    "image/webp": (".webp",),
    "audio/mpeg": (".mp3",),
    "audio/mp4": (".m4a", ".m4b"),
    "audio/ogg": (".ogg", ".oga"),
    "audio/wav": (".wav",),
    _OFFICE + "wordprocessingml.document": (".docx",),
    _OFFICE + "spreadsheetml.sheet": (".xlsx",),
    _OFFICE + "presentationml.presentation": (".pptx",),
}
#: Bytes of a part of an Office file that is read; real ones take a few thousand.
_MAX_PART = 1024 * 1024

ALLOWED = "PDF, PNG, JPEG, GIF, WebP, MP3, M4A, OGG, WAV, Word, Excel and PowerPoint"


def class_file_type(raw: bytes) -> str | None:
    """Its MIME type; ``None`` for what a class may not have."""
    mime = sniff_mime(raw)
    if mime is not None:
        # Not an SVG: it can carry scripts, and is served from the app's own address.
        return mime if mime in _NAMES else None
    # MPEG audio frames without a tag before them, and what phones record.
    if raw[:2] in (b"\xff\xf3", b"\xff\xf2", b"\xff\xfa"):
        return "audio/mpeg"
    if raw[4:11] in (b"ftypM4A", b"ftypM4B"):
        return "audio/mp4"
    return _office_type(raw) if raw[:4] == b"PK\x03\x04" else None


def _office_type(raw: bytes) -> str | None:
    """By what its parts are declared to be, which is what Office goes by,
    whatever they are called. Not one that declares a macro anywhere."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
        declared = _attributes(archive, "[Content_Types].xml", "ContentType")
        links = [
            kind
            for name in archive.namelist()
            if name.lower().endswith(".rels")
            for kind in _attributes(archive, name, "Type")
        ]
    except (zipfile.BadZipFile, KeyError, ValueError, NotImplementedError, RuntimeError, zlib.error, ElementTree.ParseError):
        return None
    if any("macro" in kind or "vbaproject" in kind for kind in (*declared, *links)):
        return None
    return next((mime for mime in _NAMES if mime.startswith(_OFFICE) and f"{mime}.main+xml" in declared), None)


def _attributes(archive: zipfile.ZipFile, part: str, name: str) -> set[str]:
    """This attribute of every element of a part, in lower case."""
    with archive.open(part) as opened:
        raw = opened.read(_MAX_PART + 1)
    text = raw.decode("utf-8-sig")
    if len(raw) > _MAX_PART or "\0" in text or "<!" in text:
        raise ValueError("Not a part as Office writes them.")
    return {element.get(name, "").lower() for element in ElementTree.fromstring(text.encode()).iter()}


def named_as(name: str, mime: str) -> str:
    """The name with an ending that fits what the file is."""
    endings = _NAMES[mime]
    return name if name.lower().endswith(endings) else name + endings[0]


def opens_in_browser(mime: str) -> bool:
    return not mime.startswith(_OFFICE)
