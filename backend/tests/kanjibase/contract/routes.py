"""Every KanjiBase HTTP route, who may call it and a request that exercises it.

``test_route_inventory`` fails when the app has a route that is not listed
here, so a new endpoint cannot ship without a decision about who may use it.
``test_permissions`` sends each request as every kind of caller.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from conftest import FIXTURES, kanji_doc

ROLES = ("nobody", "guest", "contributor", "reviewer", "admin")

EVERYONE = frozenset(ROLES)
#: Signed in with an account of any role.
ACCOUNTS = frozenset({"contributor", "reviewer", "admin"})
REVIEWERS = frozenset({"reviewer", "admin"})
ADMINS = frozenset({"admin"})
#: The guest who wrote the scene's proposal, plus reviewers.
AUTHOR_OR_REVIEWERS = frozenset({"guest", "reviewer", "admin"})
#: Anyone who can be told apart from a stranger: the proposal's author or an account.
KNOWN = frozenset({"guest", "contributor", "reviewer", "admin"})

API = "/api/v1"
DOWNLOADS = "/data"

SHEET = (FIXTURES / "real-set-test-data.json").read_bytes()
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32

Request = Callable[[dict[str, Any], str], dict[str, Any]]


def _none(ctx: dict[str, Any], role: str) -> dict[str, Any]:
    return {}


@dataclass(frozen=True)
class Route:
    method: str
    path: str
    allowed: frozenset[str]
    #: ``(ctx, role) -> kwargs`` for ``httpx.AsyncClient.request``; the url is ``path`` filled from ``ctx``.
    request: Request = field(default=_none)

    @property
    def id(self) -> str:
        return f"{self.method} {self.path}"


def body(payload: Any) -> Request:
    return lambda ctx, role: {"json": payload}


def sheet_upload(ctx, role):
    return {"files": [("files", ("real.json", SHEET, "application/octet-stream"))]}


ROUTES: list[Route] = [
    # -- health ----------------------------------------------------------------
    Route("GET", f"{API}/health", EVERYONE),
    # -- auth & users --------------------------------------------------------------
    Route("POST", f"{API}/auth/login", EVERYONE, body({"username": "admin", "password": "password123"})),
    Route(
        "POST",
        f"{API}/auth/register",
        EVERYONE,
        lambda ctx, role: {"json": {"username": f"new-{role}", "password": "password123"}},
    ),
    Route("GET", f"{API}/auth/me", ACCOUNTS),
    Route("POST", f"{API}/auth/password", ACCOUNTS, body({"current_password": "password123", "new_password": "password123"})),
    Route("GET", f"{API}/users", ADMINS),
    Route("POST", f"{API}/users", ADMINS, body({"username": "made-by-admin", "password": "password123", "role": "reviewer"})),
    Route("PATCH", f"{API}/users/{{contributor_id}}", ADMINS, body({"display_name": "Renamed"})),
    # -- content -------------------------------------------------------------------
    Route("GET", f"{API}/stats", EVERYONE),
    Route("GET", f"{API}/meta", EVERYONE),
    Route("GET", f"{API}/entities", EVERYONE),
    Route("GET", f"{API}/entities/{{kanji_id}}", EVERYONE),
    Route("GET", f"{API}/entities/{{kanji_id}}/history", EVERYONE),
    Route("GET", f"{API}/kanji/一", EVERYONE),
    Route("GET", f"{API}/kana", EVERYONE),
    Route("GET", f"{API}/revisions", EVERYONE),
    Route("GET", f"{API}/revisions/1", EVERYONE),
    Route("GET", f"{API}/releases", EVERYONE),
    Route("POST", f"{API}/releases", ADMINS, lambda ctx, role: {"json": {"tag": f"r-{role}"}}),
    Route("GET", f"{API}/reference/kanji/一", EVERYONE),
    Route("GET", f"{API}/reference/word", EVERYONE, lambda ctx, role: {"params": {"surface": "一つ"}}),
    Route("GET", f"{API}/reference/radicals", EVERYONE),
    Route("POST", f"{API}/furigana/parse", EVERYONE, body({"text": "一<ひと>つ"})),
    # -- proposals -------------------------------------------------------------------
    Route(
        "POST",
        f"{API}/proposals",
        EVERYONE,
        lambda ctx, role: {
            "json": {"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc(f"{'五六七八九'[ROLES.index(role)]}", "x")}]}
        },
    ),
    Route("GET", f"{API}/proposals", EVERYONE),
    Route("GET", f"{API}/proposals/authors", EVERYONE),
    Route(
        "POST",
        f"{API}/proposals/bulk",
        REVIEWERS,
        lambda ctx, role: {"json": {"ids": [ctx["proposal_id"]], "action": "reject"}},
    ),
    Route("GET", f"{API}/proposals/{{proposal_id}}", EVERYONE),
    Route(
        "POST",
        f"{API}/proposals/{{proposal_id}}/changes",
        AUTHOR_OR_REVIEWERS,
        lambda ctx, role: {
            "json": [{"op": "create", "entity_type": "kanji", "data": kanji_doc(f"{'十百千万円'[ROLES.index(role)]}", "x")}]
        },
    ),
    Route(
        "PUT",
        f"{API}/proposals/{{proposal_id}}/changes/{{change_id}}",
        AUTHOR_OR_REVIEWERS,
        lambda ctx, role: {"json": {"data": kanji_doc(meaning=f"jedna ({role})")}},
    ),
    Route("DELETE", f"{API}/proposals/{{proposal_id}}/changes/{{change_id}}", AUTHOR_OR_REVIEWERS),
    Route("POST", f"{API}/proposals/{{proposal_id}}/merge", REVIEWERS, body({})),
    Route("POST", f"{API}/proposals/{{proposal_id}}/reject", REVIEWERS, body({})),
    Route("POST", f"{API}/proposals/{{proposal_id}}/request-changes", REVIEWERS, body({"reason": "please"})),
    Route("POST", f"{API}/proposals/{{proposal_id}}/withdraw", frozenset({"guest"})),
    Route("POST", f"{API}/proposals/{{proposal_id}}/comments", KNOWN, body({"body": "hello"})),
    # -- checks ----------------------------------------------------------------------
    Route("GET", f"{API}/checks/rules", EVERYONE),
    Route("GET", f"{API}/checks/health", EVERYONE),
    Route(
        "POST",
        f"{API}/checks/preview",
        EVERYONE,
        body({"changes": [{"op": "create", "entity_type": "kanji", "data": kanji_doc("四", "čtyři")}]}),
    ),
    Route("POST", f"{API}/checks/fixes", EVERYONE, body({"finding_ids": ["no-such-finding"]})),
    Route("POST", f"{API}/checks/autofix", EVERYONE, body({})),
    Route("POST", f"{API}/checks/suppressions", REVIEWERS, body({"finding_id": "no-such-finding"})),
    Route("DELETE", f"{API}/checks/suppressions/no-such-finding", REVIEWERS),
    # -- imports -----------------------------------------------------------------------
    Route("POST", f"{API}/imports/preview", ACCOUNTS, sheet_upload),
    Route("POST", f"{API}/imports", ACCOUNTS, sheet_upload),
    # -- files -------------------------------------------------------------------------
    Route("POST", f"{API}/files", EVERYONE, lambda ctx, role: {"files": {"file": ("s.png", PNG, "image/png")}}),
    Route("GET", f"{API}/files/{{file_digest}}", EVERYONE),
    # -- generate & catalogue ------------------------------------------------------------
    Route("GET", f"{API}/generate/formats", EVERYONE),
    Route(
        "POST",
        f"{API}/generate",
        EVERYONE,
        lambda ctx, role: {"json": {"options": {"format": "json", "selection": {"collection_id": ctx["collection_id"]}}}},
    ),
    Route(
        "POST",
        f"{API}/generate/preview",
        EVERYONE,
        lambda ctx, role: {"json": {"options": {"format": "json", "selection": {"collection_id": ctx["collection_id"]}}}},
    ),
    Route("GET", f"{API}/jobs/no-such-job", EVERYONE),
    Route("GET", f"{API}/jobs/no-such-job/download", EVERYONE),
    Route("GET", f"{API}/catalog", EVERYONE),
    Route("GET", f"{API}/catalog/decks/{{collection_id}}/1.json", EVERYONE),
    Route("GET", f"{API}/catalog/collections/{{collection_id}}/app.json", EVERYONE),
    Route("GET", f"{API}/export", EVERYONE),
    # -- publishing ----------------------------------------------------------------------
    Route("GET", f"{API}/publishing", EVERYONE),
    Route("POST", f"{API}/publishing/build", REVIEWERS, body({})),
    # -- translations --------------------------------------------------------------------
    Route("GET", f"{API}/translations/coverage", EVERYONE),
    Route("GET", f"{API}/translations/gaps", EVERYONE, lambda ctx, role: {"params": {"lang": "en"}}),
    Route("GET", f"{API}/translations/entries/{{kanji_id}}", EVERYONE),
    # -- public downloads ----------------------------------------------------------------
    Route("GET", f"{DOWNLOADS}/cs/japonsky-kurz", EVERYONE),
    Route("HEAD", f"{DOWNLOADS}/cs/japonsky-kurz", EVERYONE),
    Route("GET", f"{DOWNLOADS}/cs/japonsky-kurz/json", EVERYONE),
    Route("HEAD", f"{DOWNLOADS}/cs/japonsky-kurz/json", EVERYONE),
]

#: How each route is registered in the app, for the inventory check.
ROUTE_TEMPLATES: dict[str, str] = {
    f"PATCH {API}/users/{{contributor_id}}": f"PATCH {API}/users/{{user_id}}",
    f"GET {API}/entities/{{kanji_id}}": f"GET {API}/entities/{{entity_id}}",
    f"GET {API}/entities/{{kanji_id}}/history": f"GET {API}/entities/{{entity_id}}/history",
    f"GET {API}/kanji/一": f"GET {API}/kanji/{{char}}",
    f"GET {API}/translations/entries/{{kanji_id}}": f"GET {API}/translations/entries/{{entity_id}}",
    f"GET {API}/revisions/1": f"GET {API}/revisions/{{revision_id}}",
    f"GET {API}/reference/kanji/一": f"GET {API}/reference/kanji/{{char}}",
    f"GET {API}/files/{{file_digest}}": f"GET {API}/files/{{digest}}",
    f"GET {API}/jobs/no-such-job": f"GET {API}/jobs/{{job_id}}",
    f"GET {API}/jobs/no-such-job/download": f"GET {API}/jobs/{{job_id}}/download",
    f"GET {API}/catalog/decks/{{collection_id}}/1.json": f"GET {API}/catalog/decks/{{collection_id}}/{{lesson_key}}.json",
    f"DELETE {API}/checks/suppressions/no-such-finding": f"DELETE {API}/checks/suppressions/{{finding_id}}",
    f"PUT {API}/proposals/{{proposal_id}}/changes/{{change_id}}": f"PUT {API}/proposals/{{proposal_id}}/changes/{{change_id}}",
    f"GET {DOWNLOADS}/cs/japonsky-kurz": f"GET {DOWNLOADS}/{{language}}/{{ordering}}",
    f"HEAD {DOWNLOADS}/cs/japonsky-kurz": f"HEAD {DOWNLOADS}/{{language}}/{{ordering}}",
    f"GET {DOWNLOADS}/cs/japonsky-kurz/json": f"GET {DOWNLOADS}/{{language}}/{{ordering}}/{{path}}",
    f"HEAD {DOWNLOADS}/cs/japonsky-kurz/json": f"HEAD {DOWNLOADS}/{{language}}/{{ordering}}/{{path}}",
}


def template_of(route: Route) -> str:
    return ROUTE_TEMPLATES.get(route.id, route.id)
