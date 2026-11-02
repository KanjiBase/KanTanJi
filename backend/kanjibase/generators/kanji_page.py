"""One standalone page per kanji, for reading on the web or embedding elsewhere.

Each page reuses the study sheet's block and adds an animated stroke order and
display toggles. Pages sit next to ``hanziwriter.js``, an ``index.html`` listing
them in study order and an ``order.json`` with the same list for other apps. They
are served as sandboxed documents, so scripts here cannot rely on storage.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from urllib.parse import quote

from kanjibase.external.reference import ATTRIBUTION, load_strokes
from kanjibase.generators.anki_templates import escape_json_for_html_script
from kanjibase.generators.material import KanjiEntry, Material
from kanjibase.generators.sheet import BAND_LABELS, CSS, _kanji_block

STROKE_LIBRARY = "hanziwriter.js"
ORDER_FILE = "order.json"

TOGGLE_LABELS = {
    "cs": {"furigana": "Furigana", "examples": "Věty", "index": "Všechna kanji", "animate": "Přehrát tahy"},
    "en": {"furigana": "Furigana", "examples": "Sentences", "index": "All kanji", "animate": "Play strokes"},
}

PAGE_CSS = """
main { --cols: 1; }
nav { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }
nav a { margin-right: auto; color: var(--accent); }
button { font: inherit; padding: 2px 10px; border: 1px solid var(--line); border-radius: 6px; background: #fff; cursor: pointer; }
.strokes { display: flex; flex-direction: column; align-items: center; gap: 4px; margin-bottom: 8px; }
.stroke-target { width: 160px; height: 160px; border: 1px solid var(--line); border-radius: 6px; background: #fff; }
.hide-ex .ex { display: none; }
.index { display: flex; flex-wrap: wrap; gap: 6px; }
.index a { font-size: 22pt; text-decoration: none; color: var(--ink); border: 1px solid var(--line); border-radius: 6px;
  padding: 4px 10px; background: #fff; }
"""

PAGE_JS = """
<script>
document.querySelectorAll('[data-toggle]').forEach(function (button) {
  button.addEventListener('click', function () { document.body.classList.toggle(button.dataset.toggle); });
});
(function () {
  var target = document.querySelector('.stroke-target');
  var source = document.getElementById('stroke-data');
  if (!target || !source || !window.HanziWriter) return;
  var data = JSON.parse(source.textContent);
  var writer = HanziWriter.create(target, target.dataset.char, {
    width: 160, height: 160, padding: 8, showCharacter: true, showOutline: true,
    charDataLoader: function () { return data; }
  });
  document.getElementById('stroke-play').addEventListener('click', function () { writer.animateCharacter(); });
})();
</script>
"""


def page_name(char: str) -> str:
    """File a kanji's page is stored in; the URL path uses the character itself."""
    return f"{ord(char):x}.html"


def stroke_library(data_dir: Path) -> Path | None:
    path = data_dir / "hanziwriter" / "hanziwriter.min.js"
    return path if path.exists() else None


def _strings(material: Material) -> dict[str, str]:
    return TOGGLE_LABELS.get(material.options.language, TOGGLE_LABELS["en"])


def _document(material: Material, title: str, body: str, *, body_class: str = "") -> bytes:
    page = f"""<!doctype html>
<html lang="{html.escape(material.options.language)}">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{CSS}{PAGE_CSS}</style>
</head>
<body class="{body_class}">
{body}
<footer>{html.escape(ATTRIBUTION)}</footer>
</body>
</html>"""
    return page.encode("utf-8")


def _strokes(entry: KanjiEntry, strings: dict[str, str], data_dir: Path) -> str:
    data = load_strokes(data_dir).get(entry.char)
    if not data or stroke_library(data_dir) is None:
        return ""
    payload = escape_json_for_html_script(json.dumps(data, ensure_ascii=False))
    return f"""
<div class="strokes">
  <div class="stroke-target" data-char="{html.escape(entry.char)}"></div>
  <button id="stroke-play" type="button">{html.escape(strings['animate'])}</button>
  <script type="application/json" id="stroke-data">{payload}</script>
</div>
<script src="{STROKE_LIBRARY}"></script>"""


def render_page(entry: KanjiEntry, material: Material, data_dir: Path) -> bytes:
    strings = _strings(material)
    labels = BAND_LABELS.get(material.options.language, BAND_LABELS["en"])
    # Relative to .../html/<kanji>, like the index's links to its pages.
    body = f"""
<nav>
  <a href="../html">{html.escape(strings['index'])}</a>
  <button type="button" data-toggle="hidden-rt">{html.escape(strings['furigana'])}</button>
  <button type="button" data-toggle="hide-ex">{html.escape(strings['examples'])}</button>
</nav>
{_strokes(entry, strings, data_dir)}
<main>{_kanji_block(entry, material, labels, paper=False)}</main>
{PAGE_JS}"""
    return _document(material, f"{entry.char} – {material.title}", body, body_class="hidden-rt")


def render_index(material: Material) -> bytes:
    links = "".join(
        f"<a href='html/{quote(entry.char)}' title='{html.escape(material.meaning(entry.data), quote=True)}'>{html.escape(entry.char)}</a>"
        for entry in material.real_kanji
    )
    body = f"""
<header><h1>{html.escape(material.title)}</h1><small>KanTanJi · {len(material.real_kanji)} kanji</small></header>
<div class="index">{links}</div>"""
    return _document(material, material.title, body)


def render_order(material: Material) -> bytes:
    document = {"title": material.title, "kanji": [entry.char for entry in material.real_kanji]}
    return json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")
