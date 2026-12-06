"""Reference lists behind the managed tags (see :mod:`kanjibase.domain.tagging`).

* Genki I + II vocabulary — ``data/genki.csv`` in this repository
  (``reading,spelling,English,lesson[,Czech]``, no header; lesson 0 =
  greetings; the optional Czech meaning is used for words the import creates).
* JLPT N5–N1 vocabulary — Jonathan Waller's lists (tanos.co.uk, CC BY) as
  packaged by open-anki-jlpt-decks (Jamie Sinclair, MIT); kanji levels from
  kanji-data (David Gouveia, MIT), which also gives WaniKani kanji levels.
* WaniKani vocabulary levels — WaniKani API v2, needs a personal token in
  ``WANIKANI_API_TOKEN``. WaniKani content may not be redistributed, so its
  extract is not committed (see ``.gitignore``); build it where it is used.

``kanjibase reference tags`` compiles each list into a small extract under
``data/external``::

    {"namespace": "jlpt",
     "kanji": {"一": ["jlpt:N5"]},
     "words": [["青い", "あおい", ["jlpt:N5"]], ...]}

A missing extract just means that namespace is not tagged.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kanjibase.domain import furigana
from kanjibase.domain.tagging import (
    TagIndex,
    clean_spelling,
    genki_tag,
    jlpt_tag,
    key_of,
    normalise_tags,
    variants,
    wk_tag,
)

logger = logging.getLogger(__name__)

GENKI_FILE = "tags-genki.json.gz"
JLPT_FILE = "tags-jlpt.json.gz"
WANIKANI_FILE = "tags-wanikani.json.gz"
TAG_FILES = (GENKI_FILE, JLPT_FILE, WANIKANI_FILE)

JLPT_VOCAB_URL = "https://raw.githubusercontent.com/jamsinclair/open-anki-jlpt-decks/main/src/n{level}.csv"
KANJI_DATA_URL = "https://raw.githubusercontent.com/davidluzgouveia/kanji-data/master/kanji.json"
WANIKANI_URL = "https://api.wanikani.com/v2/subjects?types=kanji,vocabulary,kana_vocabulary"

ATTRIBUTION = (
    "JLPT vocabulary levels: Jonathan Waller's JLPT resources (tanos.co.uk, CC BY), via "
    "open-anki-jlpt-decks by Jamie Sinclair (MIT). Kanji levels: kanji-data by David Gouveia (MIT)."
)


# --------------------------------------------------------------------------
# Genki
# --------------------------------------------------------------------------
#: Misspellings in the Genki list, fixed before anything else.
GENKI_TYPOS: dict[str, str] = {
    "いってらしゃい": "いってらっしゃい",
}

_LATIN = re.compile(r"[A-Za-zＡ-Ｚａ-ｚ]")
_PLUS_NOTE = re.compile(r"\s*\+\s*(.+)$")
_OBJECT_PREFIX = re.compile(r"^[（(]〜?[をがにで][）)]")
_NA = re.compile(r"[（(]な[）)]$")
_ALT = re.compile(r"[;；/／]")


@dataclass
class GenkiEntry:
    #: Spelling as the word is stored: with kanji if the list gives them.
    surface: str
    #: Main reading (hiragana / katakana).
    reading: str
    english: str
    lessons: list[int] = field(default_factory=list)
    #: Other readings the list gives (``よん;し;よ``).
    alternatives: list[str] = field(default_factory=list)
    #: Prefix / suffix / pattern (``〜語``, ``そんな〜``): tagged, never created.
    affix: bool = False
    #: ``きれい（な）``.
    na_adjective: bool = False
    notes: list[str] = field(default_factory=list)
    #: Meaning in the database's primary language (Czech), when the list gives one.
    translation: str = ""
    #: Kanji spelling the database uses for a word Genki writes in kana
    #: (``やせる`` -> ``痩せる``), from the optional sixth column.
    kanji_spelling: str = ""
    #: Source rows (1-based), for the report.
    rows: list[int] = field(default_factory=list)

    @property
    def kana_only(self) -> bool:
        return not furigana.kanji_in(self.surface)

    def keys(self) -> list[tuple[str, str]]:
        """Lookup keys: every reading with the spelling, and the kana form —
        Genki writes many words in kana that the database has with kanji."""
        out: dict[tuple[str, str], None] = {}
        for reading in [self.reading, *self.alternatives]:
            out.setdefault(key_of(self.surface, reading), None)
            if not self.kana_only and not self.affix:
                out.setdefault(key_of(reading, reading), None)
            if self.kanji_spelling:
                out.setdefault(key_of(self.kanji_spelling, reading), None)
        return list(out)


@dataclass
class GenkiList:
    entries: list[GenkiEntry]
    #: ``(row, message)`` — rows skipped or rewritten.
    issues: list[tuple[int, str]] = field(default_factory=list)


def parse_genki(text: str) -> GenkiList:
    """Read ``data/genki.csv``; normalise its notation, merge duplicate rows.

    Columns: reading, spelling (empty when Genki writes the word in kana),
    English, lesson, then optionally the Czech meaning and the kanji spelling
    the database uses for a kana word (``やせる,,to lose weight,7,zhubnout,痩せる``).
    """
    issues: list[tuple[int, str]] = []
    merged: dict[tuple[str, str, str], GenkiEntry] = {}
    for number, row in enumerate(csv.reader(io.StringIO(text.lstrip("﻿"))), start=1):
        if not row or not any(cell.strip() for cell in row):
            continue
        if len(row) < 4 or not row[3].strip().isdigit():
            issues.append((number, f"skipped: expected reading,spelling,English,lesson — got {row!r}"))
            continue
        reading_raw, spelling_raw, english, lesson = (cell.strip() for cell in row[:4])
        translation = row[4].strip() if len(row) > 4 else ""
        kanji_spelling = clean_spelling(row[5]) if len(row) > 5 else ""
        notes: list[str] = []

        reading = GENKI_TYPOS.get(reading_raw, reading_raw)
        if reading != reading_raw:
            issues.append((number, f"typo fixed: {reading_raw} → {reading}"))
        if match := _PLUS_NOTE.search(reading):
            notes.append(f"+ {match.group(1).strip()}")
            reading = reading[: match.start()]
        if _OBJECT_PREFIX.match(reading):
            notes.append(f"pattern {reading_raw}")
            reading = _OBJECT_PREFIX.sub("", reading)
        na = bool(_NA.search(reading))
        reading = _NA.sub("", reading)
        spelling = _NA.sub("", spelling_raw)

        # LL（エルエル）: Latin spelling, kana reading in brackets.
        if _LATIN.search(reading) and (inner := re.search(r"[（(]([^）)]+)[）)]", reading)) and furigana.is_kana(inner.group(1)):
            spelling, reading = clean_spelling(reading), inner.group(1)

        affix = any(mark in reading for mark in "〜～~")
        readings = [clean_spelling(r) for r in _ALT.split(reading) if clean_spelling(r)]
        spelling = clean_spelling(spelling)
        if not readings:
            issues.append((number, f"skipped: no reading in {reading_raw!r}"))
            continue
        if len(readings) > 1:
            notes.append(f"readings {' / '.join(readings)}")
        main, *alternatives = readings
        if not spelling and len(readings) > 1:
            # ゼロ;れい: two kana words for one meaning — keep the first.
            alternatives = []
        surface = spelling or main
        if kanji_spelling and (spelling or not furigana.kanji_in(kanji_spelling)):
            issues.append((number, f"kanji spelling {kanji_spelling!r} ignored: only for words Genki writes in kana"))
            kanji_spelling = ""
        if furigana.kanji_in(main):
            issues.append((number, f"skipped: reading {main!r} has kanji"))
            continue

        # Same kana, different kanji spelling (そば: 側 / 蕎麦) = different words.
        key = (surface, furigana.katakana_to_hiragana(main), kanji_spelling)
        entry = merged.get(key)
        if entry is None:
            entry = merged[key] = GenkiEntry(
                surface,
                main,
                english,
                alternatives=alternatives,
                affix=affix,
                na_adjective=na,
                notes=notes,
                translation=translation,
                kanji_spelling=kanji_spelling,
            )
        else:
            issues.append((number, f"duplicate of row {entry.rows[0]} ({surface}), lessons merged"))
            entry.affix = entry.affix and affix  # a word in one lesson, a suffix in another
            entry.na_adjective = entry.na_adjective or na
            if english and english.casefold() not in entry.english.casefold():
                entry.english = f"{entry.english}; {english}" if entry.english else english
            entry.translation = entry.translation or translation
        entry.rows.append(number)
        if int(lesson) not in entry.lessons:
            entry.lessons.append(int(lesson))
            entry.lessons.sort()
    return GenkiList(list(merged.values()), issues)


def compile_genki(text: str) -> dict[str, Any]:
    words: dict[tuple[str, str], set[str]] = defaultdict(set)
    aliases: set[tuple[str, str, str]] = set()
    for entry in parse_genki(text).entries:
        for key in entry.keys():
            words[key].update(genki_tag(lesson) for lesson in entry.lessons)
        if entry.kanji_spelling:
            for reading in [entry.reading, *entry.alternatives]:
                (spelled, kana), (plain, _) = key_of(entry.kanji_spelling, reading), key_of(entry.surface, reading)
                aliases.add((spelled, kana, plain))
    return {**_source("genki", {}, words), "aliases": sorted(list(a) for a in aliases)}


# --------------------------------------------------------------------------
# JLPT
# --------------------------------------------------------------------------
_GENKI_HINT = re.compile(r"^Genki_Ln\.(\d+)$")


def compile_jlpt(vocab_csv: dict[int, str], kanji_data: dict[str, Any]) -> dict[str, Any]:
    """``vocab_csv``: level (1–5) -> open-anki-jlpt-decks CSV text.

    A word on several lists keeps the easiest level. The lists also mark the
    Genki lesson of many words; those go to ``genki_hints``, which the Genki
    import uses to point at words missing from ``data/genki.csv``.
    """
    levels: dict[tuple[str, str], int] = {}
    hints: dict[tuple[str, str], set[int]] = defaultdict(set)
    for level, text in vocab_csv.items():
        for row in csv.DictReader(io.StringIO(text.lstrip("﻿"))):
            keys = variants(row.get("expression", ""), row.get("reading", ""))
            lessons = {int(m.group(1)) for t in (row.get("tags") or "").split() if (m := _GENKI_HINT.match(t))}
            for key in keys:
                levels[key] = max(levels.get(key, 0), level)
                hints[key].update(lessons)
    kanji = {char: [jlpt_tag(info["jlpt_new"])] for char, info in kanji_data.items() if info.get("jlpt_new")}
    words = {key: {jlpt_tag(level)} for key, level in levels.items()}
    source = _source("jlpt", kanji, words)
    source["genki_hints"] = sorted([s, r, sorted(ls)] for (s, r), ls in hints.items() if ls)
    return source


# --------------------------------------------------------------------------
# WaniKani
# --------------------------------------------------------------------------
def compile_wanikani(kanji_data: dict[str, Any], subjects: Iterable[dict[str, Any]] = ()) -> dict[str, Any]:
    """Kanji levels from kanji-data; with API ``subjects`` also vocabulary
    (and kanji levels from the API, which win)."""
    kanji: dict[str, set[str]] = {char: {wk_tag(info["wk_level"])} for char, info in kanji_data.items() if info.get("wk_level")}
    words: dict[tuple[str, str], set[str]] = defaultdict(set)
    for subject in subjects:
        data = subject.get("data", {})
        if data.get("hidden_at"):
            continue
        level, characters = data.get("level"), data.get("characters")
        if not level or not characters:
            continue
        kind = subject.get("object")
        if kind == "kanji":
            kanji[characters] = {wk_tag(level)}
        elif kind == "vocabulary":
            for reading in data.get("readings", []):
                if reading.get("accepted_answer", True):
                    words[key_of(characters, reading["reading"])].add(wk_tag(level))
        elif kind == "kana_vocabulary":
            words[key_of(characters, characters)].add(wk_tag(level))
    return _source("wk", {c: sorted(t) for c, t in kanji.items()}, words)


# --------------------------------------------------------------------------
# Shared
# --------------------------------------------------------------------------
def _source(namespace: str, kanji: dict[str, Iterable[str]], words: dict[tuple[str, str], set[str]]) -> dict[str, Any]:
    return {
        "namespace": namespace,
        "kanji": {char: normalise_tags(tags) for char, tags in sorted(kanji.items())},
        "words": sorted([s, r, normalise_tags(tags)] for (s, r), tags in words.items() if s and r and tags),
    }


def load_tag_sources(external: Path) -> list[dict[str, Any]]:
    from kanjibase.external.reference import _read_gz_json

    sources = []
    for name in TAG_FILES:
        path = external / name
        if path.exists():
            sources.append(_read_gz_json(path))
        else:
            logger.info("Tag list %s missing — that namespace is not tagged.", path)
    return sources


def load_tag_index(external: Path) -> TagIndex:
    return TagIndex.from_sources(load_tag_sources(external))


def _fetch(url: str, *, token: str | None = None, timeout: int = 120) -> bytes:  # pragma: no cover - network
    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": "kanjibase"})
    if token:
        request.add_header("Authorization", f"Bearer {token}")
        request.add_header("Wanikani-Revision", "20170710")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _wanikani_subjects(token: str) -> list[dict[str, Any]]:  # pragma: no cover - network
    subjects: list[dict[str, Any]] = []
    url: str | None = WANIKANI_URL
    while url:
        page = json.loads(_fetch(url, token=token))
        subjects.extend(page.get("data", []))
        url = (page.get("pages") or {}).get("next_url")
        logger.info("WaniKani: %d subjects", len(subjects))
    return subjects


def build_tag_sources(
    data_dir: Path,
    *,
    genki_path: Path | None = None,
    jlpt: bool = False,
    jlpt_dir: Path | None = None,
    kanji_data_path: Path | None = None,
    wanikani: bool = False,
    wanikani_token: str | None = None,
) -> list[str]:  # pragma: no cover - network
    """Compile the requested lists; returns the files written.

    ``jlpt_dir`` holds ``n1.csv`` … ``n5.csv`` (else downloaded);
    ``kanji_data_path`` is kanji-data's ``kanji.json`` (else downloaded).
    """
    from kanjibase.external.reference import get_reference, write_extract

    external = data_dir / "external"
    written: list[str] = []
    if genki_path is not None:
        write_extract(external / GENKI_FILE, compile_genki(genki_path.read_text(encoding="utf-8-sig")))
        written.append(GENKI_FILE)

    kanji_data: dict[str, Any] | None = None
    if jlpt or wanikani:
        raw = kanji_data_path.read_bytes() if kanji_data_path else _fetch(KANJI_DATA_URL)
        kanji_data = json.loads(raw.decode("utf-8"))

    if jlpt:
        vocab = {}
        for level in range(1, 6):
            if jlpt_dir is not None:
                vocab[level] = (jlpt_dir / f"n{level}.csv").read_text(encoding="utf-8-sig")
            else:
                vocab[level] = _fetch(JLPT_VOCAB_URL.format(level=level)).decode("utf-8-sig")
        write_extract(external / JLPT_FILE, compile_jlpt(vocab, kanji_data or {}))
        written.append(JLPT_FILE)

    if wanikani:
        subjects = _wanikani_subjects(wanikani_token) if wanikani_token else []
        if not wanikani_token:
            logger.warning("No WANIKANI_API_TOKEN — WaniKani levels for kanji only.")
        write_extract(external / WANIKANI_FILE, compile_wanikani(kanji_data or {}, subjects))
        written.append(WANIKANI_FILE)

    get_reference.cache_clear()
    return written


def load_genki_hints(external: Path) -> list[list[Any]]:
    """``[spelling, reading, [lessons]]`` the JLPT lists mark as Genki vocabulary."""
    from kanjibase.external.reference import _read_gz_json

    path = external / JLPT_FILE
    return _read_gz_json(path).get("genki_hints", []) if path.exists() else []
