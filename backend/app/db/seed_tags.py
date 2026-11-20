"""Tags for the local KanjiBase, copied from another one — for development.

``python -m app.cli seed-word-tags`` gives the kanji and words of the local
KanjiBase the tags another KanjiBase has for the same entries (by default the
public one at kantanji.eu): Genki lessons, JLPT and WaniKani levels, free
tags. A word is the same word when it has the same kanji and the same
``tango``, or failing that the same spelling and reading. Only entries with no
tags yet are touched, so real content is never overwritten. The change is
proposed, merged and released like an editor's; the next library sync brings
the tags into the app.

It signs in as the local KanjiBase's first active admin, like
``seed-word-labels`` (the development stack only). The source is only read.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import Settings
from app.db.seed_labels import SeedError, _admin_headers

#: The public KanjiBase API the tags are borrowed from.
DEFAULT_SOURCE = "https://kantanji.eu/db/api/v1"
#: Keys asked for in one request: they travel in the query string.
_BATCH = 40


async def _all(kb: httpx.AsyncClient, entity_type: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    while True:
        page = (await kb.get("/entities", params={"type": entity_type, "offset": len(items), "limit": 1000})).json()
        items.extend(page["items"])
        if not page["items"] or len(items) >= page["total"]:
            return items


def _word_keys(data: dict[str, Any]) -> list[tuple[str, ...]]:
    """How a word is recognised in the other KanjiBase: its kanji and markup,
    then its spelling and reading (the way KanjiBase's tag lists match words)."""
    from kanjibase.domain.tagging import word_key

    home = data.get("kanji") or data.get("anchor") or ""
    return [("tango", home, data["tango"]), ("word", *word_key(data["tango"]))]


async def seed_word_tags(settings: Settings, source: str = DEFAULT_SOURCE) -> dict[str, Any]:
    headers = await _admin_headers()
    async with (
        httpx.AsyncClient(base_url=settings.kanjibase_url.rstrip("/"), timeout=60) as kb,
        httpx.AsyncClient(base_url=source.rstrip("/"), timeout=60, headers={"User-Agent": "kantanji-dev-seed"}) as other,
    ):
        changes: list[dict[str, Any]] = []
        counts = {"kanji": 0, "vocab": 0}
        for entity_type in ("kanji", "vocab"):
            local = await _all(kb, entity_type)
            keys = sorted({item["key"] for item in local})
            found: dict[tuple[str, ...], list[str]] = {}
            for start in range(0, len(keys), _BATCH):
                try:
                    response = await other.get(
                        "/entities",
                        params={"type": entity_type, "keys": keys[start : start + _BATCH], "limit": 1000},
                    )
                    response.raise_for_status()
                except httpx.HTTPError as exc:
                    raise SeedError(f"Could not read {source}: {exc}") from exc
                for item in response.json()["items"]:
                    tags = item["data"].get("tags") or []
                    if not tags:
                        continue
                    if entity_type == "kanji":
                        found.setdefault(("kanji", item["data"]["char"]), tags)
                    else:
                        for key in _word_keys(item["data"]):
                            found.setdefault(key, tags)

            for item in local:
                data = item["data"]
                if data.get("tags"):
                    continue
                keys_of = [("kanji", data["char"])] if entity_type == "kanji" else _word_keys(data)
                tags = next((found[key] for key in keys_of if key in found), None)
                if tags:
                    changes.append(
                        {"op": "update", "entity_type": entity_type, "entity_id": item["id"], "data": {**data, "tags": tags}}
                    )
                    counts[entity_type] += 1

        if not changes:
            return {"kanji": 0, "vocab": 0, "release": None}

        made = await kb.post(
            "/proposals", json={"title": f"Tags borrowed from {source}", "changes": changes}, headers=headers
        )
        if made.status_code != 201:
            raise SeedError(f"KanjiBase refused the proposal: {made.text[:500]}")
        merged = await kb.post(f"/proposals/{made.json()['id']}/merge", json={}, headers=headers)
        if merged.status_code != 200:
            raise SeedError(f"KanjiBase refused the merge: {merged.text[:500]}")
        tag = f"tags-{datetime.now(timezone.utc):%Y%m%d%H%M%S}"
        released = await kb.post("/releases", json={"tag": tag, "notes": f"tags from {source}"}, headers=headers)
        if released.status_code != 201:
            raise SeedError(f"Merged, but could not tag release {tag!r}: {released.text[:300]}")
    return {**counts, "release": tag}
