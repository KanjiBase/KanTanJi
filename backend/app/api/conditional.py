"""Conditional GETs: an ``ETag`` on a response, and an empty 304 for a device
that already has it.

A device keeps copies of some responses to work offline (decks, the card
collection) and re-checks them on every sync. With ``If-None-Match`` an
unchanged one costs an empty 304 rather than the whole body again. The tag is a
hash of the body rather than a timestamp, so anything that changes what the
response says changes its tag, however it changed.
"""

from __future__ import annotations

import hashlib

from fastapi import Request, Response, status
from pydantic import BaseModel


def body_etag(body: BaseModel) -> str:
    return 'W/"' + hashlib.sha1(body.model_dump_json().encode("utf-8")).hexdigest()[:24] + '"'


def conditional(body: BaseModel, request: Request, response: Response) -> BaseModel | Response:
    """``body`` with its ``ETag``, or an empty 304 when the device has it already.

    Per user and always revalidated (``private, no-cache``): what these
    responses say depends on who asks.
    """
    etag = body_etag(body)
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    if etag in _etags(request.headers.get("if-none-match")):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    response.headers.update(headers)
    return body


def _etags(header: str | None) -> set[str]:
    if not header:
        return set()
    return {part.strip() for part in header.split(",") if part.strip()}
