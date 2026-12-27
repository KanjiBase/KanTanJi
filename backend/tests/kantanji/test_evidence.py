"""What an answer counts for depends on the form of its question."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.exercises.evidence import Evidence, weigh

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[3] / "data" / "evidence-fixtures.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda case: case["name"])
def test_an_answer_counts_for_what_its_form_proves(case):
    assert weigh(case["form"], case["credit"], case.get("options", 0)) == Evidence(
        case["counts"], case["schedules"], case["self_graded"]
    )


@pytest.mark.parametrize("case", FIXTURES["invalid"], ids=lambda case: case["name"])
def test_a_choice_needs_two_options(case):
    with pytest.raises(ValueError):
        weigh(case["form"], 1, case["options"])
