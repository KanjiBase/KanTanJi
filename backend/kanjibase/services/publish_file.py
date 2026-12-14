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
from kanjibase.external.reference import get_reference
from kanjibase.generators import kanji_page
from kanjibase.generators.material import Format, FuriganaMode, GenerateOptions, Selection, build_material
from kanjibase.services.generation import EXTENSIONS, produce

RESULT = "result.json"

#: Pages hold contributed text and share a host, and so ``localStorage``, with the
#: web UI's login. Only the published script files may run, so markup that got
#: through escaping can do nothing. No ``frame-ancestors``: pages are meant to be
#: embedded. Files store the policy they were built for, so editing this applies
#: to new pages only, and old ones keep working until those replace them.
PAGE_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
    "img-src 'self' data:; base-uri 'none'; form-action 'none'"
)
#: For pages published before files stored their policy. Never change this: those
#: pages depend on it. Change ``PAGE_POLICY`` instead.
DEFAULT_PAGE_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
    "img-src 'self' data:; base-uri 'none'; form-action 'none'"
)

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
    items = [[item.id, item.type.value, item.data] for item in state]
    path.write_text(json.dumps({"language": state.language, "items": items}), encoding="utf-8")


def read_snapshot(path: Path) -> ContentState:
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    items = (Item(id_, EntityType(type_), data) for id_, type_, data in snapshot["items"])
    return ContentState(items, language=snapshot["language"])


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
    reference = get_reference(settings.data_dir, settings.primary_language)
    pages_size = 0
    for entry in material.real_kanji:
        raw = kanji_page.render_page(entry, material, settings.data_dir, reference)
        (out / kanji_page.page_name(entry.char)).write_bytes(raw)
        pages_size += len(raw)

    order = kanji_page.render_order(material)
    (out / kanji_page.ORDER_FILE).write_bytes(order)
    files = {f"html/{kanji_page.ORDER_FILE}": _file(kanji_page.ORDER_FILE, None, JSON_MIME, len(order))}
    script = kanji_page.PAGE_JS.encode("utf-8")
    (out / kanji_page.PAGE_SCRIPT).write_bytes(script)
    files[f"html/{kanji_page.PAGE_SCRIPT}"] = _file(kanji_page.PAGE_SCRIPT, None, "text/javascript", len(script))
    library = kanji_page.stroke_library(settings.data_dir)
    if library is not None:
        raw = library.read_bytes()
        (out / kanji_page.STROKE_LIBRARY).write_bytes(raw)
        files[f"html/{kanji_page.STROKE_LIBRARY}"] = _file(kanji_page.STROKE_LIBRARY, None, "text/javascript", len(raw))
    index = kanji_page.render_index(material)
    (out / "index.html").write_bytes(index)
    files["html"] = {**_file("index.html", None, HTML_MIME, len(index) + pages_size), "policy": PAGE_POLICY}
    return {"files": files, "pages": [entry.char for entry in material.real_kanji], "policy": PAGE_POLICY}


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
