"""Permanent public links to the ready-made downloads::

    /{language}/{ordering}/{format}                  a whole ordering
    /{language}/{ordering}/{section}/{format}        one section
    /{language}/{ordering}[/{section}]/html/{kanji}  one kanji's page

Links from before there were languages (``/{ordering}/...``) are moved to the
primary language's.

Mounted outside ``/api/v1``, under ``settings.downloads_path``. Nothing here
builds: a link is answered from the current publication or not at all.
"""

from __future__ import annotations

import hashlib
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from kanjibase.api.deps import PublicationRepositoryDep, SettingsDep
from kanjibase.core.config import Settings
from kanjibase.core.errors import NotFound
from kanjibase.generators.kanji_page import page_name
from kanjibase.services.publish_file import DEFAULT_PAGE_POLICY, HTML_MIME
from kanjibase.services.publishing import ordering_language, published_root

router = APIRouter(tags=["downloads"])

RETRY_SECONDS = 300


def _preparing() -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "The downloads are being prepared."},
        headers={"Retry-After": str(RETRY_SECONDS)},
    )


def _moved(settings: Settings, ordering: str, rest: list[str]) -> RedirectResponse:
    """A link from before downloads were per language: ``/{ordering}/...`` named
    the primary language's files, so it moves under that language."""
    path = "/".join(quote(part, safe="") for part in [settings.primary_language, ordering, *rest])
    return RedirectResponse(f"{settings.downloads_root}/{path}", status_code=301)


def _locate(
    manifest: dict[str, Any], primary: str, language: str, ordering: str, parts: list[str]
) -> dict[str, Any] | None:
    """The file a link points to, looked up in the manifest and never on disk."""
    node = next(
        (
            o
            for o in manifest.get("orderings", [])
            if ordering_language(o, primary) == language and o["slug"] == ordering
        ),
        None,
    )
    if node is None or not parts:
        return None
    if "/".join(parts) not in node["files"] and not (parts[0] == "html" and len(parts) == 2):
        node = next((s for s in node["sections"] if s["slug"] == parts[0]), None)
        parts = parts[1:]
        if node is None:
            return None
    found = node["files"].get("/".join(parts))
    if found is not None:
        return found
    if len(parts) == 2 and parts[0] == "html" and parts[1] in node["pages"]:
        index = node["files"]["html"]["path"]
        page = {"path": index.rsplit("/", 1)[0] + "/" + page_name(parts[1]), "name": None, "mime": HTML_MIME}
        return {**page, "policy": node.get("page_policy")}
    return None


# One route per method: FastAPI names an operation after the first method of a
# route's set, so a shared GET/HEAD route gets one, randomly chosen, operationId.
@router.get("/{language}/{ordering}", include_in_schema=False)
@router.head("/{language}/{ordering}", include_in_schema=False)
@router.get("/{language}/{ordering}/{path:path}")
@router.head("/{language}/{ordering}/{path:path}")
async def published_file(
    language: str,
    ordering: str,
    request: Request,
    publications: PublicationRepositoryDep,
    settings: SettingsDep,
    path: str = "",
) -> Response:
    publication = await publications.current()
    if publication is None:
        return _preparing()
    if language not in settings.languages:
        rest = [ordering, *path.split("/")] if path else [ordering]
        if _locate(publication.manifest, settings.primary_language, settings.primary_language, language, rest) is None:
            raise NotFound("No such download.")
        return _moved(settings, language, rest)
    found = _locate(publication.manifest, settings.primary_language, language, ordering, path.split("/") if path else [])
    if found is None:
        raise NotFound("No such download.")
    file = published_root(settings) / found["path"]
    if not file.exists():
        # Swapped away under this request, or lost: the last publication may still have it.
        previous = await publications.previous()
        found = (
            _locate(previous.manifest, settings.primary_language, language, ordering, path.split("/") if path else [])
            if previous
            else None
        )
        file = published_root(settings) / found["path"] if found else file
        if found is None or not file.exists():
            return _preparing()  # the volume was lost; the publisher is on it

    # The path names the content, so an unchanged file keeps its tag across publications.
    tag = hashlib.sha256(found["path"].encode()).hexdigest()[:32]
    headers = {"ETag": f'"{tag}"', "Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}
    if found["mime"] == HTML_MIME:
        headers["Content-Security-Policy"] = found.get("policy") or DEFAULT_PAGE_POLICY
    if headers["ETag"] in {part.strip() for part in (request.headers.get("if-none-match") or "").split(",")}:
        return Response(status_code=304, headers=headers)
    return FileResponse(file, media_type=found["mime"], filename=found["name"], headers=headers)
