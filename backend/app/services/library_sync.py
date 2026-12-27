"""Keeping the shared library in step with KanjiBase.

KanjiBase (``backend/kanjibase``, mounted at ``/db`` by ``server.py``) is
where the kanji and vocabulary are edited, reviewed and released. This
service mirrors each of its published courses into one library deck here,
with the course's lessons as sections, every language's texts (meanings,
names, notes, examples) and coverage, and each word's importance level:

1. Read ``/catalog``: which courses are published, and the current release.
2. For each course whose release changed, fetch its app document
   (``/catalog/collections/{id}/app.json``, conditional on the revision we
   have) and apply it in one transaction (``LibraryRepository.apply_course``).
3. Archive library decks whose course left the catalogue.

That is ``kanjibase_follow = "release"``. The default, ``"latest"``, takes every
merged change without waiting for a release: the same steps, but with the
course documents built from KanjiBase's latest data
(:mod:`app.services.kanjibase_latest`).

It talks to KanjiBase over HTTP even when both run in the same process. That
keeps the two parts coupled only by a documented API — KanjiBase can move to
its own server by changing one URL — at the price of having to wait until the
server is up before syncing (see ``run_periodically``).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import session_scope
from app.repositories.library_repository import CourseResult, LibraryRepository
from app.services.assessment_error import AssessmentError
from app.services.class_plan import PlanError
from app.services.public_classes import PublicClasses

logger = logging.getLogger(__name__)

#: Postgres advisory lock key: one sync at a time, across workers and servers.
_LOCK_KEY = 0x6B616E6A  # "kanj"


class LibrarySyncError(Exception):
    """KanjiBase could not be reached, or answered with something unusable."""


class KanjiBaseBusy(LibrarySyncError):
    """KanjiBase takes no more proposals from this account for now."""


class KanjiBaseRefused(LibrarySyncError):
    """KanjiBase will not have what was sent, however often it is sent."""


class KanjiBaseClient:
    """The two KanjiBase endpoints the library needs, at the latest release."""

    #: Whether it serves the latest merge rather than the latest release.
    follows_latest = False

    def __init__(self, base_url: str, client: httpx.AsyncClient | None = None, *, timeout: float = 30.0) -> None:
        self._base = base_url.rstrip("/")
        self._client = client
        self._owns_client = client is None
        self._auth: dict[str, str] = {}
        self._timeout = timeout

    async def __aenter__(self) -> KanjiBaseClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(self._timeout, connect=5.0))
        return self

    async def __aexit__(self, *_exc: object) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _get(
        self, path: str, headers: dict[str, str] | None = None, params: dict[str, Any] | None = None
    ) -> httpx.Response:
        assert self._client is not None, "use KanjiBaseClient as an async context manager"
        try:
            response = await self._client.get(f"{self._base}{path}", headers=headers or {}, params=params)
        except httpx.HTTPError as exc:
            raise LibrarySyncError(f"KanjiBase is unreachable at {self._base}: {exc}") from exc
        if response.status_code not in (200, 304):
            raise LibrarySyncError(f"KanjiBase answered {response.status_code} for {path}")
        return response

    async def catalog(self) -> dict[str, Any]:
        return (await self._get("/catalog")).json()

    async def course(self, collection_id: str, *, revision_id: int | None) -> dict[str, Any] | None:
        """The course's app document, or ``None`` if it is unchanged since ``revision_id``."""
        headers = {"If-None-Match": f'W/"kb-{revision_id}"'} if revision_id is not None else {}
        response = await self._get(f"/catalog/collections/{collection_id}/app.json", headers)
        return None if response.status_code == 304 else response.json()

    async def search_words(self, query: str, *, limit: int) -> list[dict[str, Any]]:
        params = {"type": "vocab", "q": query, "limit": limit}
        return (await self._get("/entities", params=params)).json()["items"]

    async def words(self, entity_ids: list[str]) -> list[dict[str, Any]]:
        """Those of these words KanjiBase has."""
        if not entity_ids:
            return []
        items = (await self._get("/entities", params={"ids": entity_ids})).json()["items"]
        return [item for item in items if item["type"] == "vocab"]

    async def head(self) -> int | None:
        """The number of the newest merge, or ``None`` while there is none."""
        newest = (await self._get("/revisions", params={"limit": 1})).json()
        return newest[0]["id"] if newest else None

    async def export(self) -> dict[str, Any]:
        """Everything KanjiBase has, a few megabytes."""
        return (await self._get("/export")).json()

    async def sign_in(self, username: str, password: str) -> None:
        response = await self._post("/auth/login", {"username": username, "password": password})
        self._auth = {"Authorization": f"Bearer {response.json()['access_token']}"}

    async def propose(self, proposal: dict[str, Any]) -> int:
        """Send a proposal; returns its number."""
        return (await self._post("/proposals", proposal)).json()["id"]

    async def proposals_about(self, entity_id: str) -> dict[int, str]:
        """The status of each proposal that touches this entity, by number."""
        params = {"entity_id": entity_id, "limit": 500}
        items = (await self._get("/proposals", self._auth, params)).json()["items"]
        return {item["id"]: item["status"] for item in items}

    async def _post(self, path: str, body: dict[str, Any]) -> httpx.Response:
        assert self._client is not None, "use KanjiBaseClient as an async context manager"
        try:
            response = await self._client.post(f"{self._base}{path}", json=body, headers=self._auth)
        except httpx.HTTPError as exc:
            raise LibrarySyncError(f"KanjiBase is unreachable at {self._base}: {exc}") from exc
        if response.is_success:
            return response
        problem = f"KanjiBase answered {response.status_code} for {path}: {response.text[:300]}"
        if response.status_code == 429:
            raise KanjiBaseBusy(problem)
        if response.status_code in (400, 409, 422):
            raise KanjiBaseRefused(problem)
        raise LibrarySyncError(problem)

    async def readings(self, surface: str) -> list[dict[str, Any]]:
        """How KanjiBase's dictionary reads a written form, with its furigana."""
        return (await self._get("/reference/word", params={"surface": surface})).json()["readings"]


@dataclass
class SyncSummary:
    started_at: str
    release: str | None = None
    revision_id: int | None = None
    #: Why nothing was done, when nothing was.
    skipped: str | None = None
    courses: list[dict[str, Any]] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    archived: list[str] = field(default_factory=list)
    #: Public classes that could not be made, and why.
    public_classes_failed: list[str] = field(default_factory=list)
    error: str | None = None


#: The most recent summary, for ``GET /admin/library``. Process-local: each
#: worker reports what it did itself, which is what is useful when debugging.
LAST_SUMMARY: SyncSummary | None = None


def client_for(settings: Settings) -> KanjiBaseClient:
    """The client ``kanjibase_follow`` asks for."""
    if settings.kanjibase_follow == "latest":
        # Imported here: only this mode needs KanjiBase's own code.
        from app.services.kanjibase_latest import LatestKanjiBaseClient

        return LatestKanjiBaseClient(settings.kanjibase_url)
    return KanjiBaseClient(settings.kanjibase_url)


class LibrarySync:
    def __init__(self, settings: Settings, client: KanjiBaseClient | None = None) -> None:
        self._settings = settings
        self._client = client or client_for(settings)

    async def run(self, *, force: bool = False) -> SyncSummary:
        """One sync. ``force`` re-applies every course even if its release is unchanged."""
        global LAST_SUMMARY
        summary = SyncSummary(started_at=datetime.now(timezone.utc).isoformat())
        try:
            async with self._client as client:
                await self._run(client, summary, force=force)
        except LibrarySyncError as exc:
            summary.error = str(exc)
            logger.warning("Library sync failed: %s", exc)
        LAST_SUMMARY = summary
        return summary

    async def _run(self, client: KanjiBaseClient, summary: SyncSummary, *, force: bool) -> None:
        catalog = await client.catalog()
        summary.release = catalog.get("release")
        summary.revision_id = catalog.get("revision_id")
        if summary.revision_id is None:
            summary.skipped = "KanjiBase has no content yet."
            return
        if summary.release is None and self._settings.kanjibase_require_release and not client.follows_latest:
            summary.skipped = "KanjiBase has not tagged a release yet."
            return

        async with session_scope() as session:
            if not await _try_lock(session):
                summary.skipped = "Another sync is running."
                return
            library = LibraryRepository(session)
            public = PublicClasses.of(session)
            published = {entry["id"]: entry for entry in catalog.get("collections", [])}

            for collection_id, entry in published.items():
                deck = await library.by_collection(collection_id)
                have = None if force or deck is None or deck.archived_at else deck.kb_revision_id
                if have is not None and have == summary.revision_id:
                    summary.unchanged.append(entry.get("name", collection_id))
                    await self._public_class(session, public, deck, summary, only_missing=True)
                    continue
                document = await client.course(collection_id, revision_id=have)
                if document is None:
                    summary.unchanged.append(entry.get("name", collection_id))
                    await self._public_class(session, public, deck, summary, only_missing=True)
                    continue
                # One savepoint per course: a malformed course is reported and
                # skipped, and the others still sync.
                try:
                    async with session.begin_nested():
                        result = await library.apply_course(
                            document, primary_language=self._settings.library_primary_language
                        )
                except (KeyError, TypeError, ValueError) as exc:
                    result = CourseResult(title=entry.get("name", collection_id), notes=[f"skipped: {exc}"])
                    logger.exception("Could not apply course %s", collection_id)
                summary.courses.append(asdict(result))
                if deck := await library.by_collection(collection_id):
                    await self._public_class(session, public, deck, summary, only_missing=False)

            summary.archived = await library.archive_missing(set(published))
            await public.close_gone()

        logger.info(
            "Library synced from KanjiBase revision %s (release %s): %d course(s) updated, %d unchanged, %d archived",
            summary.revision_id,
            summary.release,
            len(summary.courses),
            len(summary.unchanged),
            len(summary.archived),
        )


    @staticmethod
    async def _public_class(session, public: PublicClasses, deck, summary: SyncSummary, *, only_missing: bool) -> None:
        """In a savepoint of its own: the course is synced whether or not its
        class can be made, and the reason is reported."""
        if deck is None or deck.archived_at is not None:
            return
        if only_missing and await public.has_class(deck):
            return
        try:
            async with session.begin_nested():
                await public.sync(deck)
        except (AssessmentError, PlanError) as exc:
            summary.public_classes_failed.append(f"{deck.title}: {exc}")
            logger.exception("Could not make the public class of %s", deck.title)


async def _try_lock(session) -> bool:
    """Transaction-scoped advisory lock; released when the transaction ends."""
    if session.bind.dialect.name != "postgresql":
        return True
    return bool(await session.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": _LOCK_KEY}))


async def run_periodically(settings: Settings) -> None:
    """The background loop started by ``app.main`` when the library is KanjiBase's.

    Waits a little first: in the combined server KanjiBase is served by this
    very process, which is not answering requests until start-up finishes.
    A failed sync is logged and retried at the next interval — the library
    simply stays as it was.
    """
    await asyncio.sleep(settings.kanjibase_start_delay_seconds)
    while True:
        try:
            await LibrarySync(settings).run()
        except Exception:  # never let the loop die
            logger.exception("Library sync crashed")
        await asyncio.sleep(max(60, settings.kanjibase_poll_seconds))
