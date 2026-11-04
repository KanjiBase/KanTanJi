"""Anki packages (.apkg), compatible with the packs the old generator shipped.

Compatibility is what matters here: people have months of review history in
these decks. Kept identical to the old generator:

* the note type (``MODEL_ID``, field and template ids, field names);
* note GUIDs — ``<char>kanji`` / ``<char>kanji-rev`` for kanji, the word's
  stored ``anki_guid`` (+ ``-rev``) for words — so re-importing a new pack
  updates cards instead of duplicating them;
* tags ``KanTanJi_Kanji``, ``KanTanJi_Tango``, ``KanTanJi_Learn_Now/Deck/Future``.

New options (no reverse cards, no stroke widget, hidden furigana or none, word
importance cut-off) only change which notes are written and their HTML.
"""

from __future__ import annotations

import html
import json
import os
import shutil
import tempfile
import time
from functools import lru_cache
from pathlib import Path

from kanjibase.domain import furigana
from kanjibase.domain.documents import readings_of
from kanjibase.external.reference import load_strokes
from kanjibase.generators import anki_templates as tpl
from kanjibase.generators.material import FuriganaMode, KanjiEntry, Material, WordEntry

MODEL_ID = 1607392319
FIELD_IDS = [1001, 1002, 1003]
TEMPLATE_ID = 2001
MODEL_NAME = "KanTanJi Anki Model"

LABEL_COLORS = {
    "ichidan": "#658B18",
    "godan": "#658B18",
    "jidoushi": "#28835F",
    "tadoushi": "#28835F",
    "i": "#ACA52F",
    "na": "#ACA52F",
    "suru": "#4A90E2",
    "fukisokuna": "#E65563",
    "meishi": "#0967A4",
}
_LABEL_KEYS = {"i": "i_adj", "na": "na_adj"}


@lru_cache
def _strings(data_dir: Path, language: str) -> dict:
    path = data_dir / "i18n" / "generators.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return data.get(language) or data.get("cs") or {"anki": {}, "utils_html": {}}


@lru_cache
def _hanziwriter_lib(data_dir: Path) -> str:
    path = data_dir / "hanziwriter" / "hanziwriter.min.js"
    if not path.exists():
        return ""
    # Idempotency guard from the old generator: AnkiDroid re-parses the page on
    # every flip; re-running the library each time stalls the drawing canvas.
    return f"<script>if(!window.HanziWriter){{\n{path.read_text(encoding='utf-8')}\n}}</script>"


def _stroke_data(data_dir: Path, char: str) -> str:
    """HanziWriter JSON for one character, or ``"{}"`` (the card then says the data is missing)."""
    data = load_strokes(data_dir).get(char)
    return json.dumps(data, ensure_ascii=False) if data else "{}"


def _label_html(label: str, strings: dict) -> str:
    key = _LABEL_KEYS.get(label, label)
    title = html.escape(strings.get(f"{key}_title", label))
    detail = html.escape(strings.get(f"{key}_detail", ""))
    color = LABEL_COLORS.get(label, "#666")
    # Same markup as the old utils_html.get_smart_label (tap to show the detail).
    return (
        "<span class=\"property-label\" onclick=\"this.querySelector('span').style.display = "
        "(this.querySelector('span').style.display === 'none' || this.querySelector('span').style.display === '') "
        f"? 'block' : 'none';\" style=\"display: inline-block; background-color: {color}; color: white; "
        "padding: 4px 8px; border-radius: 12px; font-size: 12px; font-weight: bold; font-family: Arial, sans-serif; "
        f"cursor: pointer; position: relative; margin-right: 8px;\">{title}<span style=\"display: none; "
        "position: absolute; top: 120%; left: 0; background-color: white; color: black; "
        f"border: 1px solid {color}; padding: 4px 8px; border-radius: 6px; font-size: 12px; "
        f"font-family: Arial, sans-serif; z-index: 10; min-width: 150px;\">{detail}</span></span>"
    )


#: Less important readings and notes (``onyomi-``, ``備考-``) are greyed out.
MINOR_STYLE = ' style="opacity: 0.55;"'


def _reading_label(reading: dict) -> str:
    value = reading["text"]
    minor = MINOR_STYLE if reading.get("significance") else ""
    stem, dot, rest = value.partition("・")
    if dot:
        return f'<span class="rl copyable"{minor}>{html.escape(stem)}<span class="rldt">・{html.escape(rest)}</span></span>'
    return f'<span class="rl copyable"{minor}>{html.escape(value)}</span>'


class CardBuilder:
    def __init__(self, material: Material, data_dir: Path) -> None:
        self.material = material
        self.options = material.options
        self.data_dir = data_dir
        strings = _strings(data_dir, self.options.language)
        self.t = strings.get("anki", {})
        self.labels = strings.get("utils_html", {})

    def ruby(self, text: str) -> str:
        if self.options.furigana is FuriganaMode.none:
            return html.escape(furigana.strip(text))
        return furigana.to_html(text, hidden=self.options.furigana is FuriganaMode.hide)

    def _notes(self, data: dict, size: str = "") -> str:
        if not self.options.include_notes:
            return ""
        parts = []
        for n in data.get("notes", []):
            css = (f"color: gray; font-size: {size};" if size else "") + (" opacity: 0.55;" if n.get("significance") else "")
            style = f' style="{css.strip()}"' if css else ""
            text = self.ruby(n["text"]).replace("\n", "<br>")
            label = f"<b>{self.ruby(n['label'])}</b>: " if n["label"] else ""
            parts.append(f"<div{style}>{label}{text}</div>")
        return "".join(parts)

    def kanji_notes(self, entry: KanjiEntry) -> tuple[str, str, str, str, str]:
        char = entry.char
        meaning = html.escape(self.material.meaning(entry.data))
        readings = "".join(map(_reading_label, readings_of(entry.data, "onyomi")))
        kun = "".join(map(_reading_label, readings_of(entry.data, "kunyomi")))
        if readings and kun:
            readings += "&emsp;&emsp;"
        readings += kun
        extra = self._notes(entry.data, "14pt")
        if extra:
            extra = f'<div class="o">{extra}</div>'
        return char, meaning, readings, extra, ""

    def kanji_cards(self, entry: KanjiEntry) -> list[tuple[str, str, str, str, int]]:
        char, meaning, readings, extra, _ = self.kanji_notes(entry)
        stroke = self.options.stroke_order
        data_json = _stroke_data(self.data_dir, char) if stroke else "{}"

        def widget(outline: bool, kind: str) -> str:
            return tpl.hanziwriter_widget_html(char, outline, kind, self.t, data_json) if stroke else ""

        cards = [
            (
                f'<div style="font-size: 32pt;"><span class="copyable">{html.escape(char)}</span></div>{widget(True, "quiz")}',
                f'<div>{readings}</div><div style="font-size: 26pt;"><span class="copyable">{meaning}</span></div>'
                f"{widget(True, 'result')}{extra}",
                f"{char}kanji",
                "kanji",
                0,
            )
        ]
        if self.options.reverse_cards:
            cards.append(
                (
                    f'<div style="font-size: 26pt;"><span class="copyable">{meaning}</span></div><div>{readings}</div>'
                    f"{widget(False, 'quiz')}",
                    f"{widget(False, 'result')}<br><br><div>{readings}</div>"
                    f'<div style="font-size: 26pt;"><span class="copyable">{meaning}</span></div>{extra}',
                    f"{char}kanji-rev",
                    "kanji",
                    0,
                )
            )
        return cards

    def word_cards(self, word: WordEntry) -> list[tuple[str, str, str, str, int]]:
        data = word.data
        meaning = html.escape(self.material.meaning(data))
        usage = ""
        if self.options.include_examples and data.get("examples"):
            title = f"<b class='t'>{furigana.to_html(self.t.get('usage_label', '使<つか>い方<かた>'))}:</b><br>"
            lines = "".join(
                f"<div>{self.ruby(e['text'])}{(' ' + html.escape(e['translation'])) if e.get('translation') else ''}</div>"
                for e in data["examples"]
            )
            usage = f'<div class="u">{title}{lines}</div>'
        extra = self._notes(data)
        if usage and extra:
            usage += "<br><br>" + extra
        elif extra:
            usage = extra  # the old generator dropped these by a typo; now they show
        if usage:
            usage = f'<div class="o">{usage}</div>'
        word_html = f'<div style="font-size: 28pt;"><span class="copyable">{self.ruby(data["tango"])}</span></div>'
        props = "".join(_label_html(label, self.labels) for label in data.get("labels", []))
        guid = data.get("anki_guid") or f"{data.get('kanji') or ''}.{furigana.strip(data['tango'])}tango"
        cards = [
            (
                word_html,
                f'<div class="rlbl">{props}</div><div style="font-size: 26pt;"><span class="copyable">{meaning}</span></div>{usage}',
                guid,
                "tango",
                word.significance,
            )
        ]
        if self.options.reverse_cards:
            cards.append(
                (
                    f'<div style="font-size: 26pt;"><span class="copyable">{meaning}</span></div>',
                    f'<div class="rlbl">{props}</div>{word_html}{usage}',
                    f"{guid}-rev",
                    "tango",
                    word.significance,
                )
            )
        return cards

    def rows(self) -> list[tuple[str, str, str, str, int]]:
        """Card rows in the old order: per kanji, forward cards then reverse cards."""
        output = []
        for entry in self.material.kanji:
            forward, backward = [], []
            if self.options.include_kanji and not entry.kana_block:
                cards = self.kanji_cards(entry)
                forward.append(cards[0])
                backward.extend(cards[1:])
            for word in entry.words:
                cards = self.word_cards(word)
                forward.append(cards[0])
                backward.extend(cards[1:])
            output.extend(forward)
            output.extend(backward)
        return output

    def templates(self) -> tuple[str, str]:
        scripts = tpl.FURIGANA_TOGGLE_JS
        if self.options.stroke_order:
            scripts += _hanziwriter_lib(self.data_dir) + tpl.hanziwriter_init_js(self.t)
        scripts += tpl.COPY_JS
        front = "<div class='c'>{{Q}}</div>" + scripts
        back = (
            "<div id='hw-back-marker' style='display:none'></div><div class='c qa'>{{Q}}</div><br><br>"
            "<div class='c'>{{A}}</div>" + scripts
        )
        return front, back


def render(material: Material, data_dir: Path, out_path: Path) -> int:
    """Write the .apkg; returns the number of notes."""
    from anki.collection import Collection
    from anki.import_export_pb2 import ExportAnkiPackageOptions, ExportLimit

    builder = CardBuilder(material, data_dir)
    rows = builder.rows()
    temp_dir = tempfile.mkdtemp(prefix="kanjibase-anki-")
    collection = Collection(os.path.join(temp_dir, "collection.anki2"))
    try:
        deck_id = collection.decks.id(f"KanTanJi::{material.title}")
        model = collection.models.new(MODEL_NAME)
        for index, name in enumerate(["UID", "Q", "A"]):
            fld = collection.models.new_field(name)
            fld["id"] = FIELD_IDS[index]
            fld["ord"] = index
            collection.models.add_field(model, fld)
        template = collection.models.new_template("KanTanJi")
        template["id"] = TEMPLATE_ID
        template["ord"] = 0
        template["qfmt"], template["afmt"] = builder.templates()
        collection.models.add_template(model, template)
        model["css"] = tpl.CSS
        collection.models.add(model)
        model["id"] = MODEL_ID
        collection.models.update(model)
        model = collection.models.get(MODEL_ID)
        collection.models.set_current(model)

        for question, answer, guid, kind, significance in rows:
            note = collection.new_note(model)
            note.guid = guid
            note.mod = int(time.time())
            note.fields[0], note.fields[1], note.fields[2] = guid, question, answer
            if kind == "kanji":
                note.add_tag("KanTanJi_Kanji")
            else:
                note.add_tag("KanTanJi_Tango")
                note.add_tag({0: "KanTanJi_Learn_Now", 1: "KanTanJi_Learn_Deck"}.get(significance, "KanTanJi_Learn_Future"))
            collection.add_note(note, deck_id)

        collection.export_anki_package(
            out_path=str(out_path.absolute()),
            options=ExportAnkiPackageOptions(with_scheduling=False, with_deck_configs=True, with_media=True, legacy=False),
            limit=ExportLimit(deck_id=deck_id),
        )
        return len(rows)
    finally:
        collection.close()
        time.sleep(0.1)  # let SQLite release the file on Windows
        shutil.rmtree(temp_dir, ignore_errors=True)
