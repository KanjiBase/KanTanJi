"""What a game session pays, within what games may pay in a day."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.practice_payout import PayoutRules, game_payout

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[3] / "data" / "practice-payout-fixtures.json").read_text(encoding="utf-8")
)
RULES = PayoutRules(
    per_point=FIXTURES["rules"]["per_point"],
    combo_tiers=[tuple(tier) for tier in FIXTURES["rules"]["combo_tiers"]],
    miss_penalty=FIXTURES["rules"]["miss_penalty"],
    miss_penalty_step=FIXTURES["rules"]["miss_penalty_step"],
    miss_penalty_max=FIXTURES["rules"]["miss_penalty_max"],
)


@pytest.mark.parametrize("case", FIXTURES["games"], ids=lambda case: case["name"])
def test_a_game_pays_as_the_fixtures_say(case):
    paid = game_payout(
        [tuple(answer) for answer in case["answers"]], RULES,
        flat=FIXTURES["game_rules"]["flat"], before=case["before"], per_day=FIXTURES["game_rules"]["per_day"],
    )
    assert paid == (case["pays"], case["capped"])
