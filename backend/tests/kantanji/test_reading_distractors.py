"""Wrong readings to pick from: the nearest in sound, never a right one.

The same cases hold the device's port (``npm run check:quiz``).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.exercises.similarity import pick_reading_distractors
from app.models.deck import VocabItem

FIXTURES = json.loads(
    (Path(__file__).resolve().parents[3] / "data" / "distractor-fixtures.json").read_text(encoding="utf-8")
)
WORDS = {word["id"]: word for word in FIXTURES["words"]}
ITEMS = [
    VocabItem(
        id=word["id"], deck_id="", kanji="", tango_raw=word["surface"], surface=word["surface"],
        reading=word["reading"], segments=[], imi=word["meaning"], labels=word["labels"],
    )
    for word in FIXTURES["words"]
]
BY_ID = {item.id: item for item in ITEMS}


@pytest.mark.parametrize("case", FIXTURES["reading_picks"], ids=lambda case: case["prompt"])
def test_the_nearest_readings_are_offered(case):
    picked = pick_reading_distractors(
        BY_ID[case["prompt"]], ITEMS, case["count"], case["right"], None,
        lambda item: WORDS[item.id]["lesson"],
    )
    assert picked == case["expected"]


def test_no_right_reading_is_offered():
    # 一日 is read いちにち and ついたち: offering either would make two right answers.
    picked = pick_reading_distractors(BY_ID["w2"], ITEMS, 50, ["いちにち", "ついたち"])
    assert {"いちにち", "ついたち"}.isdisjoint(picked)
    assert len(picked) == len(set(picked))
