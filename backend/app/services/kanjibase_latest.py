"""Following KanjiBase's latest merge instead of its latest release.

KanjiBase's two app endpoints (``/catalog`` and ``.../app.json``) serve the
latest *release*. To give the app every merged change as soon as it is merged,
this client builds the same course document from the latest *data* instead,
using only what KanjiBase already offers and without changing it:

* ``GET /revisions?limit=1``: the newest merge, to tell whether anything changed;
* ``GET /entities?type=collection``: which courses are published now;
* ``GET /export``: every entity at the newest merge (about 3 MB), fetched only
  when a course has to be rebuilt, and at most once per sync;
* KanjiBase's own ``build_material`` and ``app_library_document``, which turn
  that data into the document ``app.json`` would serve. They are pure functions,
  so the export rebuilt into a ``ContentState`` is all they need.

``library_sync_test.py`` checks that the document built here equals the one
KanjiBase serves for the same revision. That test catches it if the two ever
drift apart.
"""

from __future__ import annotations

from typing import Any

from kanjibase.domain.documents import CONTENT_TYPES, EntityType
from kanjibase.domain.state import ContentState, Item
from kanjibase.generators.json_deck import app_library_document
from kanjibase.generators.material import Format, GenerateOptions, Selection, build_material

from app.services.library_sync import KanjiBaseClient, LibrarySyncError

_TYPES = {entity_type.value for entity_type in CONTENT_TYPES}


def state_from_export(export: dict[str, Any]) -> ContentState:
    """KanjiBase's content state, from its ``/export`` dump.

    The dump lists each type's entities as ``{"id": ..., **data}``; the other
    top-level keys (``revision_id``, ``attribution``) are not entities.
    """
    items = []
    for kind, entries in export.items():
        if kind not in _TYPES:
            continue
        for entry in entries:
            data = dict(entry)
            items.append(Item(data.pop("id"), EntityType(kind), data))
    return ContentState(items)


class LatestKanjiBaseClient(KanjiBaseClient):
    """Same interface as :class:`KanjiBaseClient`, at the latest merge."""

    follows_latest = True

    def __init__(self, base_url: str, client=None) -> None:
        super().__init__(base_url, client)
        #: The export, rebuilt, and the releases, for this client's lifetime (one sync).
        self._state: tuple[int, ContentState] | None = None
        self._releases: list[dict[str, Any]] | None = None

    async def _release_at(self, revision_id: int) -> str | None:
        """The release tag of exactly this revision, if it is one."""
        if self._releases is None:
            self._releases = (await self._get("/releases")).json()
        return next((r["tag"] for r in self._releases if r["revision_id"] == revision_id), None)

    async def catalog(self) -> dict[str, Any]:
        newest = (await self._get("/revisions", params={"limit": 1})).json()
        if not newest:
            return {"release": None, "revision_id": None, "collections": []}
        head = newest[0]["id"]
        collections = (await self._get("/entities", params={"type": "collection", "limit": 1000})).json()["items"]
        return {
            "release": await self._release_at(head),
            "revision_id": head,
            "collections": [
                {"id": c["id"], "name": c["data"].get("name", c["id"])}
                for c in collections
                if c["data"].get("published", True)
            ],
        }

    async def _latest(self) -> tuple[int, ContentState]:
        if self._state is None:
            export = (await self._get("/export")).json()
            self._state = (export["revision_id"], state_from_export(export))
        return self._state

    async def course(self, collection_id: str, *, revision_id: int | None) -> dict[str, Any] | None:
        """The course's app document at the latest merge, or ``None`` if the
        app already has that revision."""
        head, state = await self._latest()
        if revision_id == head:
            return None
        # Mirrors KanjiBase's app.json route (kanjibase/api/v1/generate.py):
        # the whole course, every importance level, the app filters itself.
        collection = state.get(collection_id)
        if collection is None or collection.type is not EntityType.collection or not collection.data.get("published", True):
            raise LibrarySyncError(f"KanjiBase has no published course {collection_id}")
        options = GenerateOptions(
            format=Format.json,
            selection=Selection(collection_id=collection_id),
            max_significance=9,
        )
        try:
            material = build_material(state, options, every_language=True)
        except ValueError as exc:
            raise LibrarySyncError(f"KanjiBase course {collection_id}: {exc}") from exc
        return app_library_document(material, collection, release=await self._release_at(head), revision_id=head)
