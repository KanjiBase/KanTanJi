"""Load sample content into KanjiBase through its public API.

The library has exactly one source, KanjiBase (``app.services.library_sync``).
Development and the test suites still need *some* content to work with, so a
sample course ships in KanjiBase's own document format —
``kanjibase/data/samples/elementary-1-80.json`` — and this module proposes it,
merges it and tags a release, as a reviewer in KanjiBase's web UI would.

Used by ``dev_seed_kanjibase.py`` (a running KanjiBase) and ``testlib.py`` (an
in-process one). Nothing in the app itself reads the sample.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

SAMPLE = Path(__file__).resolve().parents[1] / "kanjibase" / "data" / "samples" / "elementary-1-80.json"


def sample_changes(path: Path = SAMPLE) -> tuple[str, list[dict[str, Any]]]:
    """The course's name and the proposal changes that create it."""
    document = json.loads(path.read_text(encoding="utf-8"))
    changes = [{"op": "create", "entity_type": "kanji", "data": data} for data in document["kanji"]]
    changes += [{"op": "create", "entity_type": "vocab", "data": data} for data in document["vocab"]]
    changes += [{"op": "create", "entity_type": "collection", "data": data} for data in document["collections"]]
    return document["collections"][0]["name"], changes


class SampleError(RuntimeError):
    pass


async def load_sample(
    kb: httpx.AsyncClient,
    headers: dict[str, str],
    *,
    release: str,
    path: Path = SAMPLE,
) -> str | None:
    """Propose, merge and release the sample. Returns the course's KanjiBase id,
    or ``None`` if a course of that name is already there (nothing is changed).

    ``headers`` must authenticate a KanjiBase admin: merging needs a reviewer,
    tagging a release an admin.
    """
    name, changes = sample_changes(path)
    existing = (await kb.get("/entities", params={"type": "collection"})).json().get("items", [])
    if any(item["data"].get("name") == name for item in existing):
        return None

    made = await kb.post("/proposals", json={"title": f"Sample course: {name}", "changes": changes}, headers=headers)
    if made.status_code != 201:
        raise SampleError(f"KanjiBase refused the proposal: {made.text[:500]}")
    merged = await kb.post(f"/proposals/{made.json()['id']}/merge", json={}, headers=headers)
    if merged.status_code != 200:
        raise SampleError(f"KanjiBase refused the merge: {merged.text[:500]}")
    released = await kb.post("/releases", json={"tag": release, "notes": "sample content"}, headers=headers)
    if released.status_code != 201:
        raise SampleError(f"Merged, but could not tag release {release!r}: {released.text[:300]}")

    collections = (await kb.get("/entities", params={"type": "collection"})).json()["items"]
    return next(item["id"] for item in collections if item["data"].get("name") == name)
