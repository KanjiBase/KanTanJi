"""How furigana markup is read, the same on the server and the device
(``data/furigana-fixtures.json``, also run by ``npm run check:words``)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.furigana import parse_tango

FIXTURES = json.loads((Path(__file__).parents[3] / "data" / "furigana-fixtures.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", FIXTURES["tango"], ids=lambda case: case["markup"] or "(empty)")
def test_markup_reads_as_the_device_reads_it(case):
    assert [{"text": s.text, "ruby": s.ruby} for s in parse_tango(case["markup"])] == case["segments"]
