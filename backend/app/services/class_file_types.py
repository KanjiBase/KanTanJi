"""Which files a class may have, told by their content."""

from __future__ import annotations

import io
import re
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
#: Bytes read of an Office file to tell what it is; a large one takes some thousands.
_MAX_READ = 4 * 1024 * 1024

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
    whatever they are called."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            return _declared_type(archive)
    except (zipfile.BadZipFile, KeyError, ValueError, NotImplementedError, RuntimeError, zlib.error, EOFError, ElementTree.ParseError):
        return None


def _declared_type(archive: zipfile.ZipFile) -> str | None:
    """``ValueError`` for one that has a macro, or fetches something when opened."""
    left = _MAX_READ
    declared: set[str] = set()
    for part in archive.infolist():
        if part.filename != "[Content_Types].xml" and not part.filename.lower().endswith(".rels"):
            continue
        # A few bytes in another compression can take gigabytes to unpack.
        if part.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) or part.file_size > left:
            raise ValueError("Not a part as Office writes them.")
        with archive.open(part) as opened:
            raw = opened.read(left + 1)
        left -= len(raw) + 1
        text = raw.decode("utf-8-sig")
        if left < 0 or "\0" in text or "<!" in text:
            raise ValueError("Not a part as Office writes them.")
        for element in ElementTree.fromstring(text.encode()).iter():
            declared.add(kind := element.get("ContentType", "").lower())
            link = element.get("Type", "").lower()
            if any("macro" in one or "vbaproject" in one for one in (kind, link)) or _fetches(element, link):
                raise ValueError("It has a macro, or fetches something.")
    return next((mime for mime in _NAMES if mime.startswith(_OFFICE) and f"{mime}.main+xml" in declared), None)


def _fetches(element: ElementTree.Element, link: str) -> bool:
    """A template or an object that opening the file would load from elsewhere.
    One on the author's own disk is only a name on anybody else's."""
    return (
        element.get("TargetMode", "").lower() == "external"
        and link.rsplit("/", 1)[-1] in ("attachedtemplate", "oleobject", "frame", "subdocument")
        and not re.match(r"file:///[a-z]:", element.get("Target", "").strip(), re.IGNORECASE)
    )


def named_as(name: str, mime: str) -> str:
    """The name with an ending that fits what the file is."""
    endings = _NAMES[mime]
    return name if name.lower().endswith(endings) else name + endings[0]


def opens_in_browser(mime: str) -> bool:
    return not mime.startswith(_OFFICE)
