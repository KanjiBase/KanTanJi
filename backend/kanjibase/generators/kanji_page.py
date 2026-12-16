"""One standalone page per kanji, for reading on the web or embedding elsewhere.

Carries over everything the old generator's pages did: settings that are
remembered, words that copy on click, sentences that fold, explained word
properties, and height reports to the course pages embedding them.

Pages hold contributed text and share a host with the web UI, so they are served
under a policy that forbids inline scripts: all behaviour lives in ``page.js``,
next to ``hanziwriter.js``, an ``index.html`` listing the pages in study order and
an ``order.json`` with the same list for other apps. Nothing here may use an
inline ``<script>`` with code or an ``on...=`` attribute.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from urllib.parse import quote

from kanjibase.external.reference import ATTRIBUTION, ReferenceData, load_strokes
from kanjibase.generators.anki import _LABEL_KEYS, LABEL_COLORS, _strings
from kanjibase.generators.anki_templates import escape_json_for_html_script
from kanjibase.generators.material import KanjiEntry, Material, WordEntry
from kanjibase.domain.documents import readings_of
from kanjibase.generators.sheet import CSS, _note, _reading, _ruby

STROKE_LIBRARY = "hanziwriter.js"
PAGE_SCRIPT = "page.js"
ORDER_FILE = "order.json"

STRINGS = {
    "cs": {
        "show_furigana": "Ukazovat furiganu",
        "show_sentences": "Vždy ukazovat věty",
        "show_properties": "Ukazovat vlastnosti slovíček",
        "settings": "Nastavení",
        "required": "Povinná slovíčka",
        "extended": "Budou v sadě / Rozšiřující",
        "onyomi": "Onyomi",
        "kunyomi": "Kunyomi",
        "meaning": "Význam",
        "radical": "Radikál",
        "index": "Všechna kanji",
        "copied": "Zkopírováno",
        "stroke_order": "Pořadí tahů",
    },
    "en": {
        "show_furigana": "Show furigana",
        "show_sentences": "Always show sentences",
        "show_properties": "Show word properties",
        "settings": "Settings",
        "required": "Required words",
        "extended": "Later in the set / extended",
        "onyomi": "Onyomi",
        "kunyomi": "Kunyomi",
        "meaning": "Meaning",
        "radical": "Radical",
        "index": "All kanji",
        "copied": "Copied",
        "stroke_order": "Stroke order",
    },
    "hr": {
        "show_furigana": "Prikaži furiganu",
        "show_sentences": "Uvijek prikaži rečenice",
        "show_properties": "Prikaži svojstva riječi",
        "settings": "Postavke",
        "required": "Obavezne riječi",
        "extended": "Kasnije u setu / proširene",
        "onyomi": "Onyomi",
        "kunyomi": "Kunyomi",
        "meaning": "Značenje",
        "radical": "Radikal",
        "index": "Svi kanjiji",
        "copied": "Kopirano",
        "stroke_order": "Redoslijed poteza",
    },
}

GEAR = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="currentColor" viewBox="0 0 16 16" aria-hidden="true">'
    '<path d="M9.405 1.05c-.413-1.4-2.397-1.4-2.81 0l-.1.34a1.464 1.464 0 0 1-2.105.872l-.31-.17c-1.283-.698-2.686.705-1.987 '
    "1.987l.169.311c.446.82.023 1.841-.872 2.105l-.34.1c-1.4.413-1.4 2.397 0 2.81l.34.1a1.464 1.464 0 0 1 .872 2.105l-.17.31c-.698 "
    "1.283.705 2.686 1.987 1.987l.311-.169a1.464 1.464 0 0 1 2.105.872l.1.34c.413 1.4 2.397 1.4 2.81 0l.1-.34a1.464 1.464 0 0 1 "
    "2.105-.872l.31.17c1.283.698 2.686-.705 1.987-1.987l-.169-.311a1.464 1.464 0 0 1 .872-2.105l.34-.1c1.4-.413 1.4-2.397 "
    "0-2.81l-.34-.1a1.464 1.464 0 0 1-.872-2.105l.17-.31c.698-1.283-.705-2.686-1.987-1.987l-.311.169a1.464 1.464 0 0 1-2.105-.872z"
    'M8 10.93a2.929 2.929 0 1 1 0-5.86 2.929 2.929 0 0 1 0 5.858z"/></svg>'
)

PAGE_CSS = """
body { font-size: 11pt; }
.controls { display: flex; flex-wrap: wrap; gap: 8px 20px; padding: 10px 14px; margin-bottom: 12px; border-radius: 8px;
  background: linear-gradient(to right, #f9fafb, #f3f4f6); box-shadow: 0 1px 2px #0002; }
.controls[hidden] { display: none; }
.controls label { display: flex; align-items: center; gap: 8px; font-weight: 500; cursor: pointer; }
.head { position: relative; display: flex; flex-wrap: wrap; background: #fff; border-radius: 8px; overflow: hidden;
  box-shadow: 0 2px 8px #0002; margin-bottom: 24px; }
.gear { position: absolute; top: 12px; right: 8px; padding: 12px 16px; border: 0; border-radius: 8px; color: #fff;
  background: #4f46e5; cursor: pointer; }
.gear:hover { background: #4338ca; }
.stroke { display: flex; align-items: center; justify-content: center; padding: 24px; background: linear-gradient(135deg, #e0e7ff, #f3e8ff); }
.stroke-target { width: 176px; height: 176px; display: flex; align-items: center; justify-content: center; background: #fff;
  border: 1px solid #e5e7eb; border-radius: 8px; font: 110px/1 "Noto Serif JP", "Hiragino Mincho ProN", "Yu Mincho", serif; }
.details { flex: 1; min-width: 240px; padding: 24px; }
.details h1 { margin: 0 0 12px; font-size: 20pt; color: #374151; }
.facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.facts dt { font-size: 9.5pt; color: #6b7280; }
.facts dd { margin: 0; font-size: 13pt; font-weight: 600; color: #1f2937; }
.reading b { font-weight: 700; }
.reading .ok { color: gray; font-weight: 600; }
.back { display: inline-block; margin-bottom: 8px; color: #4f46e5; font-size: 10pt; }
.vocab { display: flex; flex-wrap: wrap; gap: 24px; align-items: flex-start; }
.column { flex: 1 1 280px; max-width: 400px; min-width: 0; }
.column h2 { margin: 0 0 8px; font-size: 14pt; color: #1f2937; }
.card { margin: 8px 0; padding: 12px 16px; border-radius: 8px; box-shadow: 0 1px 3px #0002; }
.required .card { background: linear-gradient(to right, #f0fdf4, #dcfce7); }
.extended .card { background: linear-gradient(to right, #eff6ff, #dbeafe); }
.card-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; cursor: pointer; }
.word { position: relative; display: inline-block; margin: 0; font-size: 18pt; color: #1f2937; cursor: copy; }
.word::after { content: attr(data-copied); position: absolute; top: -22px; left: 100%; padding: 2px 8px; border-radius: 4px;
  background: #d9f9e6; color: #363636; font-size: 9pt; white-space: nowrap; opacity: 0; visibility: hidden;
  transition: opacity .3s, visibility .3s; }
.word.copied::after { opacity: 1; visibility: visible; }
.gloss { margin: 2px 0 0; font-size: 10pt; color: #4b5563; }
.fold { padding: 0 8px; border: 0; background: none; color: #4b5563; cursor: pointer; }
.fold::before { content: "▼"; }
.card.open .fold::before { content: "▲"; }
.more { display: none; margin-top: 8px; }
.card.open .more { display: block; }
.sentence { padding: 8px; border-radius: 4px; background: #fff; box-shadow: 0 1px 2px #0002; margin-bottom: 6px; color: #374151; }
.sentence .translation { margin-top: 4px; color: #666; }
.word-note { font-size: 10pt; color: #4b5563; margin-top: 6px; }
.properties { margin-top: 8px; }
.no-properties .properties { display: none; }
.property { position: relative; display: inline-block; margin: 0 4px 4px 0; padding: 4px 8px; border: 0; border-radius: 12px;
  color: #fff; font: 700 9pt Arial, sans-serif; cursor: pointer; }
.property span { display: none; position: absolute; top: 120%; left: 0; z-index: 10; min-width: 150px; padding: 4px 8px;
  border: 1px solid currentColor; border-radius: 6px; background: #fff; color: #000; font-weight: 400; text-align: left; }
.property.open span { display: block; }
.notes { flex: 1 1 280px; max-width: 575px; padding: 16px; border-radius: 8px; background: #dcfce7; box-shadow: 0 1px 3px #0002; }
.notes p { margin: 0 0 8px; }
.notes .title { font-style: italic; font-weight: 700; }
.no-furigana rt { visibility: hidden; }
.index { display: flex; flex-wrap: wrap; gap: 6px; }
.index a { font-size: 22pt; text-decoration: none; color: var(--ink); border: 1px solid var(--line); border-radius: 6px;
  padding: 4px 10px; background: #fff; }
@media screen { body { padding: 16px; } }
"""

PAGE_JS = r"""
(function () {
  // Storage can be blocked, for instance inside an iframe; settings then last for the visit.
  var memory = {};
  function read(key, fallback) {
    try {
      var stored = localStorage.getItem('kanjiPage.' + key);
      if (stored !== null) return stored === 'true';
    } catch (e) { /* blocked */ }
    return key in memory ? memory[key] : fallback;
  }
  function remember(key, value) {
    memory[key] = value;
    try { localStorage.setItem('kanjiPage.' + key, String(value)); } catch (e) { /* blocked */ }
  }

  // The course site embedding these pages sizes its iframe from this message.
  function sendHeightToParent() {
    setTimeout(function () {
      if (window.parent === window) return;
      var height = document.documentElement.scrollHeight;
      window.parent.postMessage({ iframeHeight: height, test: 'true' }, 'https://elf.phil.muni.cz');
    });
  }
  window.addEventListener('load', sendHeightToParent);
  window.addEventListener('resize', sendHeightToParent);

  var body = document.body;
  var cards = document.querySelectorAll('.card');
  var appliers = {
    showFurigana: function (on) { body.classList.toggle('no-furigana', !on); },
    showSentences: function (on) { cards.forEach(function (card) { card.classList.toggle('open', on); }); },
    showVocabProperties: function (on) { body.classList.toggle('no-properties', !on); }
  };
  document.querySelectorAll('[data-setting]').forEach(function (box) {
    var key = box.dataset.setting;
    box.checked = read(key, true);
    appliers[key](box.checked);
    box.addEventListener('change', function () {
      remember(key, box.checked);
      appliers[key](box.checked);
      sendHeightToParent();
    });
  });

  var controls = document.getElementById('controls');
  var gear = document.getElementById('toggleControls');
  if (controls && gear) {
    controls.hidden = read('hideControls', true);
    gear.setAttribute('aria-expanded', String(!controls.hidden));
    gear.addEventListener('click', function () {
      controls.hidden = !controls.hidden;
      gear.setAttribute('aria-expanded', String(!controls.hidden));
      remember('hideControls', controls.hidden);
      sendHeightToParent();
    });
  }

  function textWithoutReadings(node) {
    if (node.nodeType === Node.TEXT_NODE) return node.textContent;
    if (node.nodeType === Node.ELEMENT_NODE && node.tagName !== 'RT') {
      return Array.from(node.childNodes).map(textWithoutReadings).join('');
    }
    return '';
  }
  function copy(text) {
    // execCommand first: the clipboard API is refused in many embedding iframes.
    try {
      var area = document.createElement('textarea');
      area.value = text;
      area.setAttribute('readonly', '');
      area.style.position = 'fixed';
      area.style.opacity = '0';
      body.appendChild(area);
      area.select();
      var done = document.execCommand('copy');
      body.removeChild(area);
      if (done) return Promise.resolve();
    } catch (e) { /* try the other way */ }
    return navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject(new Error('copy failed'));
  }

  document.addEventListener('click', function (event) {
    var word = event.target.closest('.word');
    if (word) {
      copy(textWithoutReadings(word).trim()).then(function () {
        word.classList.add('copied');
        setTimeout(function () { word.classList.remove('copied'); }, 1200);
      }).catch(function () { /* nothing to show */ });
      return;
    }
    var property = event.target.closest('.property');
    if (property) {
      property.classList.toggle('open');
      return;
    }
    var head = event.target.closest('.card-head');
    if (head) {
      var open = head.parentElement.classList.toggle('open');
      head.querySelector('.fold').setAttribute('aria-expanded', String(open));
      sendHeightToParent();
    }
  });

  var target = document.querySelector('.stroke-target[data-char]');
  var source = document.getElementById('stroke-data');
  if (target && source && window.HanziWriter) {
    var data = JSON.parse(source.textContent);
    target.textContent = '';
    HanziWriter.create(target, target.dataset.char, {
      width: 176, height: 176, padding: 8, showOutline: true,
      charDataLoader: function () { return data; }
    }).loopCharacterAnimation();
  }
})();
"""


def page_name(char: str) -> str:
    """File a kanji's page is stored in; the URL path uses the character itself."""
    return f"{ord(char):x}.html"


def stroke_library(data_dir: Path) -> Path | None:
    path = data_dir / "hanziwriter" / "hanziwriter.min.js"
    return path if path.exists() else None


def _text(material: Material) -> dict[str, str]:
    return STRINGS.get(material.options.language, STRINGS["en"])


def _document(material: Material, title: str, body: str) -> bytes:
    page = f"""<!doctype html>
<html lang="{html.escape(material.options.language)}">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{CSS}{PAGE_CSS}</style>
</head>
<body>
{body}
<footer>{html.escape(ATTRIBUTION)}</footer>
</body>
</html>"""
    return page.encode("utf-8")


def _controls(text: dict[str, str]) -> str:
    boxes = "".join(
        f'<label><input type="checkbox" data-setting="{key}" checked>{html.escape(text[label])}</label>'
        for key, label in (
            ("showFurigana", "show_furigana"),
            ("showSentences", "show_sentences"),
            ("showVocabProperties", "show_properties"),
        )
    )
    return f'<div class="controls" id="controls" hidden>{boxes}</div>'


def _strokes(entry: KanjiEntry, text: dict[str, str], data_dir: Path) -> str:
    data = load_strokes(data_dir).get(entry.char)
    char = html.escape(entry.char)
    if not data or stroke_library(data_dir) is None:
        return f'<div class="stroke"><div class="stroke-target">{char}</div></div>'
    payload = escape_json_for_html_script(json.dumps(data, ensure_ascii=False))
    return f"""<div class="stroke">
  <div class="stroke-target" data-char="{char}" role="img" aria-label="{html.escape(text['stroke_order'])}">{char}</div>
  <script type="application/json" id="stroke-data">{payload}</script>
</div>"""


def _radical(entry: KanjiEntry, material: Material, text: dict[str, str], reference: ReferenceData) -> str:
    radical = reference.radical_of(entry.char, entry.data.get("radical"))
    if radical is None:
        return ""
    meaning = radical.get("meaning", {}).get(material.options.language, "")
    gloss = f" &emsp; {html.escape(meaning)}" if meaning else ""
    return f"<div><dt>{html.escape(text['radical'])}</dt><dd>{html.escape(radical['radical'])}{gloss}</dd></div>"


def _head(entry: KanjiEntry, material: Material, text: dict[str, str], data_dir: Path, reference: ReferenceData) -> str:
    data = entry.data
    on = ",&emsp;".join(map(_reading, readings_of(data, "onyomi"))) or "–"
    kun = ",&emsp;".join(map(_reading, readings_of(data, "kunyomi"))) or "–"
    return f"""<section class="head">
  <button class="gear" id="toggleControls" type="button" aria-controls="controls" aria-label="{html.escape(text['settings'])}">{GEAR}</button>
  {_strokes(entry, text, data_dir)}
  <div class="details">
    <a class="back" href="../html">{html.escape(text['index'])}</a>
    <h1>{html.escape(entry.char)}</h1>
    <dl class="facts">
      <div><dt>{html.escape(text['onyomi'])}</dt><dd class="reading">{on}</dd></div>
      <div><dt>{html.escape(text['meaning'])}</dt><dd>{html.escape(material.meaning(data))}</dd></div>
      <div><dt>{html.escape(text['kunyomi'])}</dt><dd class="reading">{kun}</dd></div>
      {_radical(entry, material, text, reference)}
    </dl>
  </div>
</section>"""


def _property(label: str, strings: dict[str, str]) -> str:
    key = _LABEL_KEYS.get(label, label)
    title = html.escape(strings.get(f"{key}_title", label))
    detail = html.escape(strings.get(f"{key}_detail", ""))
    color = html.escape(LABEL_COLORS.get(label, "#666"))
    return f'<button class="property" type="button" style="background-color: {color}">{title}<span>{detail}</span></button>'


def _card(word: WordEntry, material: Material, strings: dict[str, str], text: dict[str, str]) -> str:
    data = word.data
    parts = []
    if material.options.include_examples:
        for example in data.get("examples", []):
            translation = html.escape(example.get("translation", ""))
            parts.append(
                f'<div class="sentence"><div lang="ja">{_ruby(example["text"], material, paper=False)}</div>'
                + (f'<div class="translation">{translation}</div>' if translation else "")
                + "</div>"
            )
    if material.options.include_notes:
        for label, note_text, minor in (_note(n, material, False) for n in data.get("notes", [])):
            parts.append(f'<div class="word-note"{minor}>' + (f"<b>{label}</b>: " if label else "") + f"{note_text}</div>")
    if data.get("labels"):
        pills = "".join(_property(label, strings) for label in data["labels"])
        parts.append(f'<div class="properties">{pills}</div>')
    fold = '<button class="fold" type="button" aria-expanded="true"></button>' if parts else ""
    return f"""<div class="card open">
  <div class="card-head">
    <div>
      <p class="word" lang="ja" data-copied="{html.escape(text['copied'])}">{_ruby(data['tango'], material, paper=False)}</p>
      <p class="gloss">{html.escape(material.meaning(data))}</p>
    </div>
    {fold}
  </div>
  <div class="more">{''.join(parts)}</div>
</div>"""


def _column(kind: str, words: list[WordEntry], material: Material, strings: dict[str, str], text: dict[str, str]) -> str:
    if not words:
        return ""
    cards = "".join(_card(word, material, strings, text) for word in words)
    return f'<div class="column {kind}"><h2>{html.escape(text[kind])}</h2>{cards}</div>'


def _notes(entry: KanjiEntry, material: Material) -> str:
    notes = entry.data.get("notes", []) if material.options.include_notes else []
    if not notes:
        return ""
    paragraphs = "".join(
        f"<p{minor}>" + (f'<span class="title">{label}</span>: ' if label else "") + f"{note_text}</p>"
        for label, note_text, minor in (_note(n, material, False) for n in notes)
    )
    return f'<aside class="notes">{paragraphs}</aside>'


def render_page(entry: KanjiEntry, material: Material, data_dir: Path, reference: ReferenceData) -> bytes:
    text = _text(material)
    strings = _strings(data_dir, material.options.language).get("utils_html", {})
    required = [word for word in entry.words if word.significance == 0]
    extended = [word for word in entry.words if word.significance > 0]
    library = f'<script src="{STROKE_LIBRARY}"></script>' if stroke_library(data_dir) else ""
    body = f"""
{_controls(text)}
{_head(entry, material, text, data_dir, reference)}
<section class="vocab">
  {_column("required", required, material, strings, text)}
  {_column("extended", extended, material, strings, text)}
  {_notes(entry, material)}
</section>
{library}
<script src="{PAGE_SCRIPT}"></script>"""
    return _document(material, entry.char, body)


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
