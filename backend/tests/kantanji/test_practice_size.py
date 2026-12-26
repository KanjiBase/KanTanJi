"""How much one practice may ask: as much as the learner likes, up to a limit.

Needs Postgres, migrated to head: ``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest

from app.models.preference import MAX_SET

pytestmark = pytest.mark.skipif(
    not os.environ.get("KANTANJI_DATABASE_URL"), reason="KANTANJI_DATABASE_URL is not set"
)

KANA = "あいうえおかきくけこさしすせそ"


@pytest.fixture
async def large(api, register):
    """A learner with a deck of more words than one practice takes."""
    auth = await register("student")
    words = [f"{a}{b}" for a in KANA for b in KANA][: MAX_SET + 1]
    entries = [{"kanji": "", "vocab": [{"tango": word, "imi": word} for word in words]}]
    made = await api.post("/decks/import", json={"slug": "l", "title": "Large", "entries": entries}, headers=auth)
    assert made.status_code == 201, made.text
    deck = (await api.get(f"/decks/{made.json()['deck']['id']}", headers=auth)).json()
    return auth, deck["id"], [word for entry in deck["entries"] for word in entry["vocab"]]


async def _practise(api, auth, deck: str, answers: list[dict]) -> dict:
    operation = {
        "op_id": str(uuid.uuid4()), "kind": "practice.finished", "decks": [{"deck_id": deck}], "meaning_language": "cs",
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "answers": [{"deck_id": deck, **answer} for answer in answers],
    }
    response = await api.post("/sync", json={"operations": [operation]}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["results"][0]


async def test_a_practice_can_be_as_long_as_the_learner_likes_up_to_the_limit(api, large):
    auth, deck, words = large
    cards = [{"mode": "card_meaning", "item": f"word:{word['id']}", "rating": "good"} for word in words]
    assert (await _practise(api, auth, deck, cards))["status"] == "rejected"
    assert (await _practise(api, auth, deck, cards[:MAX_SET]))["status"] == "applied"
    typed = [{"mode": "imi_to_reading", "vocab_id": word["id"], "text": word["reading"]} for word in words[:120]]
    assert (await _practise(api, auth, deck, typed))["status"] == "applied"
    states = (await api.get("/schedule", headers=auth)).json()["states"]
    assert sorted(one["skill"] for one in states) == ["meaning"] * MAX_SET + ["recall"] * 120
