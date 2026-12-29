"""Regenerate Yashiro's authored art and the manifest.

    python games/yashiro/assets/src/build.py [towers|yokai|world|places|ui|charms|title|fx|fxscenes|audio ...]

Needs numpy and Pillow (fonttools for fonts.py). With part names it rebuilds only those.

Writes the SVG sprites, the generated textures and sounds, and assets/manifest.json. Fonts, the
Kenney files and the shaders are kept as files; their manifest entries are listed here too, so
the manifest has one source.
"""

from __future__ import annotations

import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

OUT = os.path.dirname(HERE)


def main(only: list[str]) -> None:
    parts = ["towers", "yokai", "world", "places", "ui", "charms", "title", "fx", "fxscenes", "audio"]
    manifest_path = os.path.join(OUT, "manifest.json")
    entries: dict = {}
    if only and os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8") as fh:
            entries = json.load(fh)["assets"]
    for name in parts:
        if only and name not in only:
            continue
        entries.update(importlib.import_module(name).build(OUT))
    entries.update(static_entries())
    doc = {"version": 1, "root": "res://assets/", "assets": dict(sorted(entries.items()))}
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    print(f"{len(entries)} ids -> manifest.json")


def static_entries() -> dict:
    e = {
        "font.ui": {"type": "font", "path": "fonts/NotoSansJP-Yashiro.ttf"},
        "font.brush": {"type": "font", "path": "fonts/YujiSyuku-Yashiro.ttf"},
        "font.latin": {"type": "font", "path": "fonts/NotoSans-Latin.ttf"},
    }
    for name in ("palette", "washi", "flash", "dissolve"):
        e[f"shader.{name}"] = {"type": "shader", "path": f"shaders/{name}.gdshader"}
    return e


if __name__ == "__main__":
    main(sys.argv[1:])
