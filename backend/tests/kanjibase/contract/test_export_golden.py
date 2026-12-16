"""What KanTanJi and other consumers read, pinned byte for byte.

KanTanJi's library is synced from these documents (see
``app/services/library_sync.py``); any change to them is a change to its input
and must come with an update of the sync. Ids and timestamps are replaced by
readable placeholders. When a change is intended, rerun with
``KB_UPDATE_SNAPSHOTS=1`` and review the snapshot diff.
"""

from __future__ import annotations

import json

from contract.conftest import Course
from contract.helpers import entity_names, match_snapshot, normalise


def sorted_by_content(items: list) -> list:
    """Lists the API orders by random ids, in an order that does not depend on them."""
    return sorted(items, key=lambda item: json.dumps(item, ensure_ascii=False, sort_keys=True))


async def test_export(client, course: Course):
    names = await entity_names(client)
    export = normalise((await client.get("/export")).json(), names)
    for key, value in export.items():
        if isinstance(value, list):
            export[key] = sorted_by_content(value)
    match_snapshot("export.json", export)


async def test_catalog(client, course: Course):
    names = await entity_names(client)
    match_snapshot("catalog.json", normalise((await client.get("/catalog")).json(), names))


async def test_app_library_document(client, course: Course):
    names = await entity_names(client)
    response = await client.get(f"/catalog/collections/{course.collection_id}/app.json")
    match_snapshot("app-library.json", {"etag": response.headers["etag"], "document": normalise(response.json(), names)})


async def test_mobile_decks(client, course: Course):
    decks = {key: (await client.get(f"/catalog/decks/{course.collection_id}/{key}.json")).json() for key in ("1", "2")}
    match_snapshot("mobile-decks.json", decks)
