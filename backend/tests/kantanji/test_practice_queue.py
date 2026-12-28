"""Which items a game session is dealt: mostly fading, some known, a little new."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from app.models.schedule import ItemState
from app.services.practice_queue import Candidate, deal

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[3] / "data" / "queue-fixtures.json").read_text(encoding="utf-8")
)
STATES = [ItemState(**state) for state in FIXTURES["states"]]
NOW = datetime.fromisoformat(FIXTURES["now"])


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda case: case["name"])
def test_a_hand_is_dealt_as_the_fixtures_say(case):
    candidates = [Candidate(one["item"], one.get("new_order")) for one in case["candidates"]]
    dealt = deal(
        candidates, STATES, skills=case["skills"], size=case["size"], now=NOW,
        offset_minutes=case["offset"], mix=case["mix"],
    )
    assert [[one.item, one.standing] for one in dealt] == case["dealt"]
