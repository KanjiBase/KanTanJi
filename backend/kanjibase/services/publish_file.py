"""Build one public download, in a process of its own.

    python -m kanjibase.services.publish_file < job.json

A generator can need gigabytes, or never finish. Run from here, the worst it can
do is lose its own link: :mod:`kanjibase.services.publishing` starts one process
per file, and neither the web server nor the other files share its fate. A job
names a snapshot of the content, the options and an empty output directory,
which ends up holding the files and a ``result.json`` describing them.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from kanjibase.core.config import Settings, get_settings
from kanjibase.domain.documents import EntityType
from kanjibase.domain.state import ContentState, Item
from kanjibase.generators import kanji_page
from kanjibase.generators.material import Format, FuriganaMode, GenerateOptions, Selection, build_material
from kanjibase.services.generation import EXTENSIONS, produce

RESULT = "result.json"

#: Link name -> how that file differs from the default options.
PACKS: dict[str, dict[str, Any]] = {
    "anki": {"format": Format.anki, "max_significance": 1},
    "anki-advanced": {"format": Format.anki, "max_significance": 2},
    "pdf": {"format": Format.pdf, "furigana": FuriganaMode.show},
    "html": {"format": Format.html},
    "json": {"format": Format.json},
    "lively": {"format": Format.lively},
}
HTML_MIME = EXTENSIONS[Format.html][1]
JSON_MIME = "application/json"


def options_for(fmt: str, selection: Selection, title: str, language: str) -> GenerateOptions:
    return GenerateOptions(**({"language": language, "title": title, "selection": selection} | PACKS[fmt]))


def write_snapshot(state: ContentState, path: Path) -> None:
    path.write_text(json.dumps([[item.id, item.type.value, item.data] for item in state]), encoding="utf-8")


def read_snapshot(path: Path) -> ContentState:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return ContentState(Item(id_, EntityType(type_), data) for id_, type_, data in rows)


def _file(path: str, name: str | None, mime: str, size: int) -> dict[str, Any]:
    return {"path": path, "name": name, "mime": mime, "size": size}


def _pack(state: ContentState, fmt: str, options: GenerateOptions, settings: Settings, out: Path) -> dict[str, Any]:
    extension, mime = EXTENSIONS[options.format]
    relative = f"{fmt}.{extension}"
    name, _ = produce(state, options, settings, out / relative)
    if fmt == "anki-advanced":
        name = f"{Path(name).stem}-advanced{Path(name).suffix}"
    return {"files": {fmt: _file(relative, name, mime, (out / relative).stat().st_size)}, "pages": []}


def _pages(state: ContentState, options: GenerateOptions, settings: Settings, out: Path) -> dict[str, Any]:
    material = build_material(state, options)
    pages_size = 0
    for entry in material.real_kanji:
        raw = kanji_page.render_page(entry, material, settings.data_dir)
        (out / kanji_page.page_name(entry.char)).write_bytes(raw)
        pages_size += len(raw)

    order = kanji_page.render_order(material)
    (out / kanji_page.ORDER_FILE).write_bytes(order)
    files = {f"html/{kanji_page.ORDER_FILE}": _file(kanji_page.ORDER_FILE, None, JSON_MIME, len(order))}
    library = kanji_page.stroke_library(settings.data_dir)
    if library is not None:
        raw = library.read_bytes()
        (out / kanji_page.STROKE_LIBRARY).write_bytes(raw)
        files[f"html/{kanji_page.STROKE_LIBRARY}"] = _file(kanji_page.STROKE_LIBRARY, None, "text/javascript", len(raw))
    index = kanji_page.render_index(material)
    (out / "index.html").write_bytes(index)
    files["html"] = _file("index.html", None, HTML_MIME, len(index) + pages_size)
    return {"files": files, "pages": [entry.char for entry in material.real_kanji]}


def run(job: dict[str, Any], settings: Settings) -> None:
    state = read_snapshot(Path(job["snapshot"]))
    options = GenerateOptions.model_validate(job["options"])
    out = Path(job["out"])
    out.mkdir(parents=True, exist_ok=True)
    if job["fmt"] == "html":
        result = _pages(state, options, settings, out)
    else:
        result = _pack(state, job["fmt"], options, settings, out)
    # Written last: its presence is what says the directory is complete.
    (out / RESULT).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


def _restrain(memory_mb: int) -> None:
    """Stay under the memory limit, and yield the CPU to the web server."""
    try:
        import resource
    except ImportError:  # Windows has neither
        return
    limit = memory_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    os.nice(10)


def main() -> None:
    job = json.load(sys.stdin)
    _restrain(job["memory_mb"])
    run(job, get_settings())


if __name__ == "__main__":
    main()
