"""Study sheets: one block per kanji with readings, meaning and its words.

The same HTML is offered as a download (with tap-to-reveal furigana) and
rendered to PDF (furigana shown or left out, since paper cannot be tapped).
Words are grouped as in the old PDFs: learnable now, later in this lesson, and
later in the course (smaller, greyed).
"""

from __future__ import annotations

import html
from datetime import date

from kanjibase.domain import furigana
from kanjibase.domain.documents import readings_of
from kanjibase.external.reference import ATTRIBUTION, ReferenceData
from kanjibase.generators.material import FuriganaMode, KanjiEntry, Material, WordEntry

BAND_LABELS = {
    "cs": {"now": "", "deck": "později v lekci", "future": "později v kurzu", "on": "音", "kun": "訓", "imi": "意味"},
    "en": {"now": "", "deck": "later in this lesson", "future": "later in the course", "on": "音", "kun": "訓", "imi": "意味"},
    "hr": {"now": "", "deck": "kasnije u lekciji", "future": "kasnije u tečaju", "on": "音", "kun": "訓", "imi": "意味"},
}

CSS = """
@page { size: A4; margin: 12mm; @bottom-right { content: counter(page); font-size: 8pt; color: #888; } }
:root { --ink: #1d1b19; --muted: #77716a; --line: #e4ddd3; --accent: #b4442f; --paper: #fffdf9;
  /* Latin first: Japanese fonts lack letters like č and misplace their accents. */
  --text-font: system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", "DejaVu Sans",
    "Noto Sans JP", "Hiragino Sans", "Yu Gothic", "Noto Sans CJK JP", sans-serif; }
* { box-sizing: border-box; }
body { margin: 0; color: var(--ink); background: var(--paper);
  font-family: var(--text-font); font-size: 10.5pt; }
header { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 2px solid var(--ink);
  padding-bottom: 4px; margin-bottom: 10px; }
header h1 { font-size: 16pt; margin: 0; }
header small { color: var(--muted); }
main { display: grid; grid-template-columns: repeat(var(--cols), 1fr); gap: 8px 14px; }
.k { border: 1px solid var(--line); border-radius: 6px; padding: 6px 8px; break-inside: avoid; background: #fff; }
.k-head { display: grid; grid-template-columns: 54pt 1fr; gap: 2px 10px; align-items: center; }
.glyph { grid-row: span 3; font-size: 42pt; line-height: 1; text-align: center;
  font-family: "Noto Serif JP", "Hiragino Mincho ProN", "Yu Mincho", serif; }
.glyph.no-kanji { width: 42pt; height: 42pt; line-height: 40pt; margin: 0 auto; font-size: 11pt; color: var(--muted);
  border: 1.5px dashed var(--muted); border-radius: 4px; font-family: inherit; }
.k.kana { break-inside: auto; }
.row { display: flex; gap: 6px; align-items: baseline; }
.tag { color: var(--accent); font-size: 8pt; min-width: 18pt; }
.reading b { font-weight: 600; }
.reading .ok { color: var(--muted); }
.meaning { font-weight: 700; }
.lesson { color: var(--muted); font-size: 7.5pt; text-align: right; }
table { width: 100%; border-collapse: collapse; margin-top: 4px; }
td { border-top: 1px solid var(--line); padding: 3px 4px; vertical-align: top; }
td.w { width: 40%; font-size: 12pt; }
tr.deck td, tr.future td { font-size: 8.5pt; color: var(--muted); }
tr.deck td.w, tr.future td.w { font-size: 10pt; }
.band { font-size: 7pt; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }
.ex { font-size: 8.5pt; color: var(--muted); }
.labels span { font-size: 7pt; border: 1px solid var(--line); border-radius: 8px; padding: 0 5px; margin-right: 3px; }
.note { font-size: 8.5pt; color: var(--muted); margin-top: 3px; }
ruby rt { font-size: 55%; color: var(--accent); }
.hidden-rt rt { visibility: hidden; }
footer { margin-top: 12px; font-size: 7pt; color: var(--muted); }
@media screen { body { padding: 24px; max-width: 1100px; margin: 0 auto; } .k { cursor: default; } }
"""

TOGGLE_JS = """
<script>
document.addEventListener('click', function () { document.body.classList.toggle('hidden-rt'); });
</script>
"""


def _ruby(text: str, material: Material, paper: bool) -> str:
    mode = material.options.furigana
    if mode is FuriganaMode.none or (mode is FuriganaMode.hide and paper):
        return html.escape(furigana.strip(text))
    return furigana.to_html(text)


#: Less important readings and notes (``onyomi-``, ``備考-``) are greyed out.
MINOR_STYLE = " style='opacity: 0.55'"


def _reading(reading: dict) -> str:
    value = reading["text"]
    minor = MINOR_STYLE if reading.get("significance") else ""
    stem, dot, rest = value.partition("・")
    if dot:
        return f"<b{minor}>{html.escape(stem)}</b><span class='ok'{minor}>・{html.escape(rest)}</span>"
    return f"<b{minor}>{html.escape(value)}</b>"


def _note(note: dict, material: Material, paper: bool) -> tuple[str, str, str]:
    """(label, text, style attribute) of a note; the text keeps its line breaks."""
    text = _ruby(note["text"], material, paper).replace("\n", "<br>")
    return _ruby(note["label"], material, paper), text, MINOR_STYLE if note.get("significance") else ""


def _word_row(word: WordEntry, material: Material, paper: bool) -> str:
    band = "now" if word.significance == 0 else ("deck" if word.significance == 1 else "future")
    parts = [f"<div class='meaning'>{html.escape(material.meaning(word.data))}</div>"]
    if word.data.get("labels"):
        parts.append("<div class='labels'>" + "".join(f"<span>{html.escape(x)}</span>" for x in word.data["labels"]) + "</div>")
    if material.options.include_examples:
        for example in word.data.get("examples", []):
            translation = f" — {html.escape(example['translation'])}" if example.get("translation") else ""
            parts.append(f"<div class='ex'>{_ruby(example['text'], material, paper)}{translation}</div>")
    return f"<tr class='{band}'><td class='w'>{_ruby(word.data['tango'], material, paper)}</td><td>{''.join(parts)}</td></tr>"


def _kanji_block(entry: KanjiEntry, material: Material, labels: dict[str, str], paper: bool) -> str:
    data = entry.data
    on = "、".join(map(_reading, readings_of(data, "onyomi"))) or "–"
    kun = "、".join(map(_reading, readings_of(data, "kunyomi"))) or "–"
    rows = []
    previous_band = "now"
    for word in sorted(entry.words, key=lambda w: min(w.significance, 2)):
        band = "now" if word.significance == 0 else ("deck" if word.significance == 1 else "future")
        if band != previous_band and labels[band]:
            rows.append(f"<tr><td colspan='2' class='band'>{labels[band]}</td></tr>")
            previous_band = band
        rows.append(_word_row(word, material, paper))
    notes = ""
    if material.options.include_notes:
        for label, text, minor in (_note(n, material, paper) for n in data.get("notes", [])):
            notes += f"<div class='note'{minor}>" + (f"<b>{label}</b>: " if label else "") + f"{text}</div>"
    lesson = f"<div class='lesson'>{html.escape(entry.lesson)}</div>" if entry.lesson else ""
    if entry.kana_block:
        # An empty kanji slot: these words have no kanji, so no readings or meaning either.
        head = f"""<div class="glyph no-kanji">{html.escape(entry.char)}</div>"""
    else:
        head = f"""<div class="glyph">{html.escape(entry.char)}</div>
    <div class="row reading"><span class="tag">{labels['on']}</span>{on}</div>
    <div class="row reading"><span class="tag">{labels['kun']}</span>{kun}</div>
    <div class="row"><span class="tag">{labels['imi']}</span><span class="meaning">{html.escape(material.meaning(data))}</span></div>"""
    return f"""
<section class="k{' kana' if entry.kana_block else ''}">
  {lesson}
  <div class="k-head">
    {head}
  </div>
  {notes}
  {f"<table>{''.join(rows)}</table>" if rows else ""}
</section>"""


def render_html(material: Material, *, paper: bool = False, reference: ReferenceData | None = None) -> str:
    labels = BAND_LABELS.get(material.options.language, BAND_LABELS["en"])
    blocks = "".join(_kanji_block(entry, material, labels, paper) for entry in material.kanji)
    hidden = material.options.furigana is FuriganaMode.hide and not paper
    return f"""<!doctype html>
<html lang="{html.escape(material.options.language)}">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(material.title)}</title>
<style>{CSS}</style>
</head>
<body class="{'hidden-rt' if hidden else ''}" style="--cols: {material.options.columns}">
<header><h1>{html.escape(material.title)}</h1><small>KanTanJi · {len(material.real_kanji)} kanji · {date.today().isoformat()}</small></header>
<main>{blocks}</main>
<footer>{html.escape(ATTRIBUTION)}</footer>
{TOGGLE_JS if hidden else ""}
</body>
</html>"""


def render(material: Material) -> bytes:
    return render_html(material).encode("utf-8")


def render_pdf(material: Material) -> bytes:  # pragma: no cover - depends on system libraries
    from weasyprint import HTML

    return HTML(string=render_html(material, paper=True)).write_pdf()
