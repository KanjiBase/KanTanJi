"""Word labels for the sample course, into a running KanjiBase — for development.

``python -m app.cli seed-word-labels`` gives the words of KanjiBase's sample
course (``kanjibase/data/samples/elementary-1-80.json``) the labels the sample
file has — godan / ichidan, transitive / intransitive, い / な adjectives, する
verbs — so a development library has tags to filter by. Only words with no
labels yet are touched, and only those matching the sample (same kanji, same
word), so real content is never overwritten. The change is proposed, merged
and released, as an editor would in KanjiBase's web UI; the next library sync
brings the tags into the app.

It signs in as KanjiBase's first active admin by minting a token in-process,
which only works where KanjiBase runs in the same server: the development
stack.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import Settings


class SeedError(RuntimeError):
    pass


async def _admin_headers() -> dict[str, str]:
    from kanjibase.core.config import get_settings as kb_settings
    from kanjibase.db import session as kb_session
    from kanjibase.db.models import UserRole
    from kanjibase.repositories import UserRepository
    from kanjibase.services.auth import AuthService

    async with kb_session.session_scope() as session:
        users = UserRepository(session)
        admin = next((u for u in await users.list() if u.role is UserRole.admin and u.active), None)
        if admin is None:
            raise SeedError("KanjiBase has no admin yet (set KANJIBASE_ADMIN_PASSWORD and restart).")
        return {"Authorization": f"Bearer {AuthService(users, kb_settings()).token_for(admin)}"}


async def seed_word_labels(settings: Settings) -> dict[str, Any]:
    from kanjibase.core.config import get_settings as kb_settings

    sample = json.loads(
        (kb_settings().data_dir / "samples" / "elementary-1-80.json").read_text(encoding="utf-8")
    )
    wanted = {
        (word.get("kanji"), word["tango"]): word["labels"]
        for word in sample["vocab"]
        if word.get("labels")
    }
    headers = await _admin_headers()
    async with httpx.AsyncClient(base_url=settings.kanjibase_url.rstrip("/"), timeout=60) as kb:
        changes = []
        offset = 0
        while True:
            page = (await kb.get("/entities", params={"type": "vocab", "offset": offset, "limit": 1000})).json()
            for item in page["items"]:
                data = item["data"]
                labels = wanted.get((data.get("kanji"), data["tango"]))
                if labels and not data.get("labels"):
                    changes.append(
                        {"op": "update", "entity_type": "vocab", "entity_id": item["id"], "data": {**data, "labels": labels}}
                    )
            offset += len(page["items"])
            if not page["items"] or offset >= page["total"]:
                break
        if not changes:
            return {"updated": 0, "release": None}

        made = await kb.post(
            "/proposals", json={"title": "Word labels for the sample course", "changes": changes}, headers=headers
        )
        if made.status_code != 201:
            raise SeedError(f"KanjiBase refused the proposal: {made.text[:500]}")
        merged = await kb.post(f"/proposals/{made.json()['id']}/merge", json={}, headers=headers)
        if merged.status_code != 200:
            raise SeedError(f"KanjiBase refused the merge: {merged.text[:500]}")
        tag = f"labels-{datetime.now(timezone.utc):%Y%m%d%H%M%S}"
        released = await kb.post("/releases", json={"tag": tag, "notes": "sample word labels"}, headers=headers)
        if released.status_code != 201:
            raise SeedError(f"Merged, but could not tag release {tag!r}: {released.text[:300]}")
    return {"updated": len(changes), "release": tag}
