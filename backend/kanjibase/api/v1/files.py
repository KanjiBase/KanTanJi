"""Uploading and serving asset files.

Uploading only stores the bytes; the asset (title, licence, links) is created
through a proposal like any other content.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import FileResponse

from kanjibase.api.deps import SettingsDep
from kanjibase.core.errors import InvalidData, NotFound
from kanjibase.services.storage import LocalStorage, sniff_mime

router = APIRouter(prefix="/files", tags=["assets"])


@router.post("", status_code=201)
async def upload(file: Annotated[UploadFile, File()], settings: SettingsDep) -> dict[str, Any]:
    raw = await file.read(settings.max_upload_bytes + 1)
    if len(raw) > settings.max_upload_bytes:
        raise InvalidData(f"Files may be at most {settings.max_upload_bytes // (1024 * 1024)} MB.")
    if not raw:
        raise InvalidData("Empty file.")
    mime = sniff_mime(raw)
    digest = LocalStorage(settings.storage_dir).put(raw)
    return {"file": digest, "mime": mime, "size": len(raw), "name": file.filename}


@router.get("/{digest}")
async def download(digest: str, settings: SettingsDep) -> FileResponse:
    path = LocalStorage(settings.storage_dir).path(digest)
    if path is None:
        raise NotFound("File not found.")
    mime = sniff_mime(path.read_bytes()[:4096])
    return FileResponse(
        path,
        media_type=mime,
        headers={
            "X-Content-Type-Options": "nosniff",
            # SVGs can carry scripts; never let a served file run any.
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
            "Cache-Control": "public, max-age=31536000, immutable",
        },
    )
