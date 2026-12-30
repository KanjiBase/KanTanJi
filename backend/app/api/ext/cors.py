"""Cross-origin rules by path: any web page may call the external API with a
bearer token (it sends no cookies), while the app's own API keeps its list."""

from __future__ import annotations

from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send


class CorsByPath:
    def __init__(self, app: ASGIApp, *, open_prefix: str, origins: list[str], expose: list[str]) -> None:
        common = dict(allow_credentials=False, allow_methods=["*"], allow_headers=["*"], expose_headers=expose)
        self._prefix = open_prefix
        self._open = CORSMiddleware(app, allow_origins=["*"], **common)
        self._listed = CORSMiddleware(app, allow_origins=origins, **common)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "") if scope["type"] == "http" else ""
        opened = path == self._prefix or path.startswith(self._prefix + "/")
        await (self._open if opened else self._listed)(scope, receive, send)
