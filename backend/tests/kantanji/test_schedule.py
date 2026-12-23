"""The schedule: what each answer does to it, and that it can always be worked
out again from the answers.

Those that go through the API need Postgres, migrated to head:
``KANTANJI_DATABASE_URL``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services import fsrs

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[3] / "data" / "schedule-fixtures.json").read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda case: case["name"])
def test_reviews_do_what_the_reference_does(case):
    memory = None
    for step in case["reviews"]:
        if memory is not None:
            assert fsrs.retrievability(memory, step["after_days"]) == pytest.approx(step["retrievability"])
        memory = fsrs.review(memory, step["rating"], step["after_days"])
        assert memory.stability == pytest.approx(step["stability"])
        assert memory.difficulty == pytest.approx(step["difficulty"])
        assert fsrs.interval(memory) == step["interval"]


def test_credit_is_a_rating():
    assert [fsrs.rating_of(credit) for credit in (0, 0.5, 1)] == ["again", "hard", "good"]
