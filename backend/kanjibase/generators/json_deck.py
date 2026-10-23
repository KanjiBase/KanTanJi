"""JSON exports.

* ``deck`` — exactly the shape the mobile app imports from ``data/decks/*.json``
  (``backend/app/services/deck_io.py``): ``[{kanji, kunyomi, onyomi, vocab: [{tango, imi}]}]``.
  Once the mobile backend reads from here, it no longer needs JSON files at all.
* ``lively`` — the same shape the old generator produced for LivelyKanji.
"""

from __future__ import annotations

import json
from typing import Any

from kanjibase.generators.material import Material


def deck_document(material: Material) -> list[dict[str, Any]]:
    out = []
    for entry in material.kanji:
        out.append(
            {
                "kanji": entry.char,
                "kunyomi": ", ".join(entry.data.get("kunyomi", [])),
                "onyomi": ", ".join(entry.data.get("onyomi", [])),
                "vocab": [{"tango": w.data["tango"], "imi": material.meaning(w.data)} for w in entry.words],
            }
        )
    return out


def render(material: Material) -> bytes:
    return json.dumps(deck_document(material), ensure_ascii=False, indent=1).encode("utf-8")
