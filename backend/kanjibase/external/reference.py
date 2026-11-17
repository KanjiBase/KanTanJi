"""Public reference data used to fill in and cross-check entries.

* KANJIDIC2 (EDRDG, CC BY-SA 4.0) — readings, classical radical, stroke count,
  grade, JLPT level and English meanings per kanji.
* JmdictFurigana (Doublevil, CC BY-SA 4.0, derived from JMdict) — every written
  form with its readings and how each reading splits over the characters.
* Kangxi 214 radicals with Czech/English meanings (bundled from the old repo).
* hanzi-writer-data-ja (mnako, from AnimCJK, Arphic Public License; licence in
  ``data/external/licenses``) — stroke data for the Anki stroke-order quiz.

The raw dumps are large, so ``kanjibase reference build`` compiles them once into
small gzipped JSON files under ``data/external``; the server only reads those.
When they are missing the checks that need them are skipped, never failed.
"""

from __future__ import annotations

import gzip
import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from kanjibase.domain import furigana
from kanjibase.domain.tagging import TagIndex

logger = logging.getLogger(__name__)

KANJIDIC_FILE = "kanjidic.json.gz"
FURIGANA_FILE = "jmdict-furigana.json.gz"
STROKES_FILE = "hanzi-writer-ja.json.gz"

KANJIDIC_URL = "http://www.edrdg.org/kanjidic/kanjidic2.xml.gz"
FURIGANA_URL = "https://github.com/Doublevil/JmdictFurigana/releases/latest/download/JmdictFurigana.json.zip"
#: The repository's default branch is ``master``.
STROKES_URL = "https://github.com/mnako/hanzi-writer-data-ja/archive/refs/heads/master.tar.gz"

ATTRIBUTION = (
    "Kanji and word reference data: KANJIDIC2 and JMdict by the Electronic Dictionary Research "
    "and Development Group (EDRDG), CC BY-SA 4.0; furigana alignment from JmdictFurigana by "
    "Doublevil, CC BY-SA 4.0."
)


@dataclass
class ReferenceData:
    #: char -> {"on": [...], "kun": [...], "rad": int, "strokes": int, "grade": int|None, "jlpt": int|None, "en": [...]}
    kanjidic: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: surface -> {reading (hiragana): furigana markup}
    words: dict[str, dict[str, str]] = field(default_factory=dict)
    #: Kangxi number -> radical info incl. localised ``meaning``
    radicals: dict[int, dict[str, Any]] = field(default_factory=dict)
    #: Genki / JLPT / WaniKani lists behind the managed tags (see ``tag_sources``)
    tags: TagIndex = field(default_factory=TagIndex)

    @property
    def has_kanjidic(self) -> bool:
        return bool(self.kanjidic)

    @property
    def has_words(self) -> bool:
        return bool(self.words)

    def radical_of(self, char: str, override: int | None = None) -> dict[str, Any] | None:
        number = override or self.kanjidic.get(char, {}).get("rad")
        return self.radicals.get(number) if number else None

    def readings_of(self, surface: str) -> dict[str, str]:
        return self.words.get(surface, {})

    def is_irregular(self, surface: str, reading: str) -> bool | None:
        """``True`` when the dictionary only splits the reading over a group of
        characters (jukujikun / ateji). ``None`` when the word is unknown."""
        markup = self.words.get(surface, {}).get(furigana.katakana_to_hiragana(reading))
        if markup is None:
            return None
        return furigana.parse(markup).has_group


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------
def _read_gz_json(path: Path) -> Any:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def load_radicals(radicals_dir: Path, language: str) -> dict[int, dict[str, Any]]:
    base_path = radicals_dir / "kangxi-214.json"
    if not base_path.exists():
        return {}
    base = json.loads(base_path.read_text(encoding="utf-8"))
    meanings: dict[str, dict[str, str]] = {}
    for lang_path in radicals_dir.glob("kangxi-214.*.json"):
        meanings[lang_path.name.split(".")[1]] = json.loads(lang_path.read_text(encoding="utf-8"))
    out = {}
    for key, entry in base.items():
        number = int(key)
        out[number] = {
            **entry,
            "meaning": {lang: m[key] for lang, m in meanings.items() if key in m}
            or {"en": entry.get("meaning_en", "")},
        }
    return out


def load_reference(data_dir: Path, language: str = "cs") -> ReferenceData:
    external = data_dir / "external"
    data = ReferenceData(radicals=load_radicals(data_dir / "radicals", language))
    if (external / KANJIDIC_FILE).exists():
        data.kanjidic = _read_gz_json(external / KANJIDIC_FILE)
    else:
        logger.warning("KANJIDIC2 extract missing (%s) — reading/radical checks skipped.", external / KANJIDIC_FILE)
    if (external / FURIGANA_FILE).exists():
        data.words = _read_gz_json(external / FURIGANA_FILE)
    else:
        logger.warning("JmdictFurigana extract missing (%s) — word reading checks skipped.", external / FURIGANA_FILE)
    from kanjibase.external.tag_sources import load_tag_index

    data.tags = load_tag_index(external)
    return data


@lru_cache
def get_reference(data_dir: Path, language: str = "cs") -> ReferenceData:
    return load_reference(data_dir, language)


# --------------------------------------------------------------------------
# Building the compact extracts
# --------------------------------------------------------------------------
def _int(text: str | None) -> int | None:
    try:
        return int(text) if text else None
    except ValueError:
        return None


def compile_kanjidic(xml_stream) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for _, elem in ET.iterparse(xml_stream, events=("end",)):
        if elem.tag != "character":
            continue
        literal = elem.findtext("literal")
        if literal:
            readings = elem.findall(".//rmgroup/reading")
            out[literal] = {
                "on": [r.text for r in readings if r.get("r_type") == "ja_on" and r.text],
                "kun": [r.text.replace(".", "・") for r in readings if r.get("r_type") == "ja_kun" and r.text],
                "rad": _int(elem.findtext(".//rad_value[@rad_type='classical']")),
                "strokes": _int(elem.findtext(".//misc/stroke_count")),
                "grade": _int(elem.findtext(".//misc/grade")),
                "jlpt": _int(elem.findtext(".//misc/jlpt")),
                "freq": _int(elem.findtext(".//misc/freq")),
                "en": [m.text for m in elem.findall(".//rmgroup/meaning") if m.get("m_lang") is None and m.text],
            }
        elem.clear()
    return out


def compile_furigana(entries: Iterable[dict[str, Any]]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for entry in entries:
        text, reading = entry.get("text", ""), entry.get("reading", "")
        if not furigana.kanji_in(text):
            continue
        segments = [
            furigana.Segment(part["ruby"], part.get("rt"), group=len(part["ruby"]) > 1 and bool(part.get("rt")))
            for part in entry.get("furigana", [])
        ]
        out.setdefault(text, {})[furigana.katakana_to_hiragana(reading)] = furigana.from_segments(segments)
    return out


def compile_strokes(files: Iterable[tuple[str, bytes]]) -> dict[str, Any]:
    """``(name, raw json)`` of ``data/<char>.json`` files -> ``{char: stroke data}``."""
    out: dict[str, Any] = {}
    for name, raw in files:
        stem = Path(name).name.removesuffix(".json")
        if len(stem) == 1:
            out[stem] = json.loads(raw.decode("utf-8"))
    return out


@lru_cache
def load_strokes(data_dir: Path) -> dict[str, Any]:
    """Stroke data per character (empty when the extract is missing)."""
    path = data_dir / "external" / STROKES_FILE
    if not path.exists():
        logger.warning("Stroke data missing (%s) — Anki stroke-order cards will say so.", path)
        return {}
    return _read_gz_json(path)


def write_extract(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))


def build_reference(
    data_dir: Path,
    *,
    kanjidic_path: Path | None = None,
    furigana_path: Path | None = None,
    strokes_path: Path | None = None,
) -> None:  # pragma: no cover - network
    """Download (unless paths are given) and compile all extracts.

    ``strokes_path``: a local checkout of hanzi-writer-data-ja (its ``data/``
    folder or the repository root).
    """
    import io
    import tarfile
    import urllib.request
    import zipfile

    external = data_dir / "external"

    if kanjidic_path is None:
        logger.info("Downloading %s", KANJIDIC_URL)
        raw = urllib.request.urlopen(KANJIDIC_URL, timeout=120).read()
        stream = gzip.GzipFile(fileobj=io.BytesIO(raw))
    else:
        stream = gzip.open(kanjidic_path, "rb") if kanjidic_path.suffix == ".gz" else open(kanjidic_path, "rb")
    with stream:
        write_extract(external / KANJIDIC_FILE, compile_kanjidic(stream))

    if furigana_path is None:
        logger.info("Downloading %s", FURIGANA_URL)
        raw = urllib.request.urlopen(FURIGANA_URL, timeout=120).read()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            name = next(n for n in archive.namelist() if n.endswith(".json"))
            entries = json.loads(archive.read(name).decode("utf-8-sig"))
    else:
        entries = json.loads(furigana_path.read_text(encoding="utf-8-sig"))
    write_extract(external / FURIGANA_FILE, compile_furigana(entries))

    if strokes_path is None:
        logger.info("Downloading %s", STROKES_URL)
        raw = urllib.request.urlopen(STROKES_URL, timeout=300).read()
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
            files = [
                (m.name, archive.extractfile(m).read())  # type: ignore[union-attr]
                for m in archive.getmembers()
                if m.isfile() and "/data/" in m.name and m.name.endswith(".json")
            ]
    else:
        folder = strokes_path / "data" if (strokes_path / "data").is_dir() else strokes_path
        files = [(p.name, p.read_bytes()) for p in folder.glob("*.json")]
    write_extract(external / STROKES_FILE, compile_strokes(files))
    get_reference.cache_clear()
    load_strokes.cache_clear()
