"""Search over kanji and words the way a learner types.

A plain substring match on the stored JSON misses most of what people search
for: furigana markup splits a word (``一<いち>年<ねん>生<せい>`` never contains
``いちねん``), kun'yomi carry okurigana dots (``ひと・つ``), on'yomi are
katakana, and meanings carry accents and capitals. Here every searchable field
is folded once into a plain form, and a query is folded the same way:

* Japanese — NFKC (half-width kana, full-width Latin), katakana to hiragana,
  okurigana dots and dashes dropped; words are searched by surface (``一年生``)
  and by reading (``いちねんせい``);
* Latin — case and accents ignored (``prvni`` finds ``první``); a romaji term
  also searches readings (``gakkou`` finds 学校, ``ichi`` finds 一);
* kanji — a query holding kanji finds each of them (``学校`` finds 学 and 校),
  and a kanji is also found through a word listed under it that the query
  names exactly.

Each whitespace- or comma-separated term must match; results are ranked by how
well (exact, then prefix, then substring) and in which field they matched.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from kanjibase.domain import furigana
from kanjibase.domain.documents import EntityType, reading_texts, readings_of, word_home
from kanjibase.domain.tagging import tag_matches, tag_sort_key

EXACT, PREFIX, SUBSTRING = 3, 2, 1

#: Field weights: a hit on the character itself outranks a reading, which
#: outranks a meaning, which outranks an example sentence.
CHAR, READING, MINOR_READING, WORD, MEANING, VIA_WORD, EXTRA = 10, 5, 3, 5, 3, 2, 1

#: Marks inside readings that are not part of the sound: okurigana dots,
#: prefix/suffix dashes and tildes.
_READING_MARKS = re.compile(r"[・.．\-‐－~～〜\s]")
_TERM_SPLIT = re.compile(r"[\s,、，;；]+")
_TOKEN_SPLIT = re.compile(r"[^\w]+")
_KEEP_MARKS = {"゙", "゚"}  # kana voicing marks survive accent stripping


def fold(text: str) -> str:
    """Case, accent, width and kana-script insensitive form of ``text``."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join(c for c in unicodedata.normalize("NFD", text) if c in _KEEP_MARKS or not unicodedata.combining(c))
    return furigana.katakana_to_hiragana(unicodedata.normalize("NFC", text))


def fold_reading(text: str) -> str:
    return _READING_MARKS.sub("", fold(text))


# -- romaji ------------------------------------------------------------------

_ROMAJI: dict[str, str] = {}


def _table() -> dict[str, str]:
    if _ROMAJI:
        return _ROMAJI
    rows = {
        "": "あいうえお",
        "k": "かきくけこ", "g": "がぎぐげご", "s": "さしすせそ", "z": "ざじずぜぞ",
        "t": "たちつてと", "d": "だぢづでど", "n": "なにぬねの", "h": "はひふへほ",
        "b": "ばびぶべぼ", "p": "ぱぴぷぺぽ", "m": "まみむめも", "r": "らりるれろ",
    }
    for consonant, kana in rows.items():
        for vowel, char in zip("aiueo", kana):
            _ROMAJI[consonant + vowel] = char
    _ROMAJI.update({
        "ya": "や", "yu": "ゆ", "yo": "よ", "wa": "わ", "wo": "を", "wi": "うぃ", "we": "うぇ",
        "shi": "し", "chi": "ち", "tsu": "つ", "fu": "ふ", "ji": "じ", "si": "し", "ti": "ち",
        "tu": "つ", "hu": "ふ", "zi": "じ", "di": "ぢ", "du": "づ", "dzu": "づ",
        "fa": "ふぁ", "fi": "ふぃ", "fe": "ふぇ", "fo": "ふぉ", "va": "ゔぁ", "vi": "ゔぃ", "vu": "ゔ",
        "je": "じぇ", "she": "しぇ", "che": "ちぇ", "nn": "ん", "n'": "ん",
    })
    small = {"a": "ゃ", "u": "ゅ", "o": "ょ"}
    for start, char in {
        "k": "き", "g": "ぎ", "n": "に", "h": "ひ", "b": "び", "p": "ぴ", "m": "み", "r": "り",
    }.items():
        for vowel, tail in small.items():
            _ROMAJI[f"{start}y{vowel}"] = char + tail
    for start, char in {"sh": "し", "ch": "ち", "j": "じ", "sy": "し", "ty": "ち", "zy": "じ", "jy": "じ", "cy": "ち"}.items():
        for vowel, tail in small.items():
            _ROMAJI[f"{start}{vowel}"] = char + tail
    return _ROMAJI


#: Macrons and circumflexes of Hepburn long vowels, spelled out.
_LONG_VOWELS = str.maketrans({"ā": "aa", "ī": "ii", "ū": "uu", "ē": "ei", "ō": "ou", "â": "aa", "î": "ii", "û": "uu", "ê": "ei", "ô": "ou"})


def romaji_to_kana(text: str) -> str | None:
    """Hiragana for a romaji term, or ``None`` if it is not plain romaji."""
    text = unicodedata.normalize("NFKC", text).casefold().translate(_LONG_VOWELS).replace("-", "ー")
    if not text or not re.fullmatch(r"[a-zー']+", text):
        return None
    table = _table()
    out: list[str] = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "ー":
            out.append(c)
            i += 1
            continue
        # Doubled consonant: small tsu (gakkou, matcha).
        if c not in "aiueon'" and i + 1 < len(text) and (text[i + 1] == c or text[i : i + 3] == "tch"):
            out.append("っ")
            i += 1
            continue
        for size in (3, 2, 1):
            chunk = text[i : i + size]
            if chunk in table:
                out.append(table[chunk])
                i += size
                break
        else:
            if c == "n":  # syllabic n before a consonant or at the end
                out.append("ん")
                i += 1
            elif c == "m" and i + 1 < len(text) and text[i + 1] in "bpm":  # shimbun
                out.append("ん")
                i += 1
            else:
                return None
    return "".join(out)


# -- index -------------------------------------------------------------------


@dataclass(frozen=True)
class Term:
    text: str
    #: The term as hiragana when it was typed in romaji.
    kana: str | None
    kanji: tuple[str, ...]

    @classmethod
    def of(cls, raw: str) -> Term:
        text = fold_reading(raw) if furigana.is_kana(furigana.katakana_to_hiragana(raw)) else fold(raw)
        return cls(text, romaji_to_kana(raw), tuple(dict.fromkeys(furigana.kanji_in(raw))))


def terms(query: str) -> list[Term]:
    return [Term.of(part) for part in _TERM_SPLIT.split(query.strip()) if part]


def _level(term: str, value: str) -> int:
    if not term or not value:
        return 0
    if value == term:
        return EXACT
    if value.startswith(term):
        return PREFIX
    # A lone character inside longer text is noise (every meaning has an "a"),
    # unless it is a kanji: 学 should find 学校.
    if term in value and (len(term) > 1 or furigana.is_kanji(term)):
        return SUBSTRING
    return 0


@dataclass
class _Field:
    weight: int
    values: list[str]
    #: Reading fields also accept the romaji form of a term.
    kana: bool = False

    def score(self, term: Term) -> int:
        best = 0
        candidates = [term.text, term.kana] if self.kana and term.kana else [term.text]
        for value in self.values:
            for candidate in candidates:
                best = max(best, _level(candidate, value) if candidate else 0)
        return best * self.weight


def _meaning_values(meanings: dict[str, str]) -> list[str]:
    """Each meaning whole and word by word, so ``one`` is exact in ``one, first``."""
    out: list[str] = []
    for text in meanings.values():
        folded = fold(text)
        out.append(folded)
        out.extend(p.strip() for p in re.split(r"[,;/、]", folded) if p.strip())
        out.extend(t for t in _TOKEN_SPLIT.split(folded) if t)
    return out


def _word_forms(tango: str) -> list[str]:
    return [fold(furigana.strip(tango)), fold_reading(furigana.reading(tango))]


@dataclass
class _Entry:
    id: str
    type: str
    key: str
    fields: list[_Field] = field(default_factory=list)
    #: Kanji only: surface and reading of each word listed under it.
    words: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


def _kanji_entry(entity_id: str, key: str, data: dict[str, Any]) -> _Entry:
    main = [fold_reading(r["text"]) for k in ("onyomi", "kunyomi") for r in readings_of(data, k) if not r["significance"]]
    minor = [fold_reading(r["text"]) for k in ("onyomi", "kunyomi") for r in readings_of(data, k) if r["significance"]]
    # The stem before an okurigana dot is a reading of its own (ひと・つ -> ひと).
    stems = [fold(re.split(r"[・.．]", r)[0]) for r in reading_texts(data, "kunyomi") if re.search(r"[・.．]", r)]
    return _Entry(
        entity_id,
        EntityType.kanji.value,
        key,
        [
            _Field(READING, main + stems, kana=True),
            _Field(MINOR_READING, minor, kana=True),
            _Field(MEANING, _meaning_values(data.get("meaning") or {})),
            _Field(EXTRA, [fold(t) for t in data.get("tags") or []]),
        ],
        tags=list(data.get("tags") or []),
    )


def _vocab_entry(entity_id: str, key: str, data: dict[str, Any]) -> _Entry:
    examples = data.get("examples") or []
    return _Entry(
        entity_id,
        EntityType.vocab.value,
        key,
        [
            _Field(WORD, _word_forms(data.get("tango", "")), kana=True),
            _Field(MEANING, _meaning_values(data.get("meaning") or {})),
            _Field(EXTRA, [form for ex in examples for form in _word_forms(ex.get("text", ""))], kana=True),
            _Field(EXTRA, [fold(ex.get("translation", "")) for ex in examples]),
            _Field(EXTRA, [fold(t) for t in data.get("tags") or []]),
        ],
        tags=list(data.get("tags") or []),
    )


class SearchIndex:
    """Folded, in-memory view of every kanji and word, built once per revision."""

    def __init__(self, rows: Iterable[tuple[str, str, str, dict[str, Any]]]) -> None:
        """``rows``: (id, type, key, data), in the order unranked results should keep."""
        self.entries: dict[str, list[_Entry]] = defaultdict(list)
        kanji: dict[str, _Entry] = {}
        words: list[tuple[str | None, list[str]]] = []
        for entity_id, entity_type, key, data in rows:
            if entity_type == EntityType.kanji.value:
                entry = _kanji_entry(entity_id, key, data)
                kanji[key] = entry
            elif entity_type == EntityType.vocab.value:
                entry = _vocab_entry(entity_id, key, data)
                words.append((word_home(data), _word_forms(data.get("tango", ""))))
            else:
                continue
            self.entries[entity_type].append(entry)
        for home, forms in words:
            if home in kanji:
                kanji[home].words.extend(forms)

    def tagged(self, entity_type: EntityType, tag: str, *, keys: Iterable[str] | None = None) -> list[str]:
        """Ids of the entries carrying ``tag`` (a whole tag or a namespace such as
        ``genki``), in tag order — Genki lesson, JLPT N5 first, WaniKani level —
        then in the order they were added."""
        wanted = set(keys) if keys is not None else None
        found: list[tuple[tuple[int, int, str], int, str]] = []
        for position, entry in enumerate(self.entries.get(entity_type.value, [])):
            if wanted is not None and entry.key not in wanted:
                continue
            matching = [t for t in entry.tags if tag_matches(t, tag)]
            if matching:
                found.append((min(map(tag_sort_key, matching)), position, entry.id))
        found.sort()
        return [entity_id for _, _, entity_id in found]

    def search(
        self, entity_type: EntityType, query: str, *, keys: Iterable[str] | None = None, tag: str | None = None
    ) -> list[str]:
        """Ids of the matching entries, best first; ``keys`` limits them to those
        keys, ``tag`` to entries carrying that tag (see :meth:`tagged`)."""
        query_terms = terms(query)
        if not query_terms:
            return self.tagged(entity_type, tag, keys=keys) if tag else []
        wanted = set(keys) if keys is not None else None
        scored: list[tuple[int, int, str]] = []
        for position, entry in enumerate(self.entries.get(entity_type.value, [])):
            if wanted is not None and entry.key not in wanted:
                continue
            if tag and not any(tag_matches(t, tag) for t in entry.tags):
                continue
            total = 0
            for term in query_terms:
                best = max((f.score(term) for f in entry.fields), default=0)
                if entry.type == EntityType.kanji.value:
                    if entry.key in term.kanji:
                        best = max(best, (EXACT if term.text == entry.key else PREFIX) * CHAR)
                    if any(term.text == w or term.kana == w for w in entry.words):
                        best = max(best, EXACT * VIA_WORD)
                if not best:
                    break
                total += best
            else:
                scored.append((-total, position, entry.id))
        scored.sort()
        return [entity_id for _, _, entity_id in scored]
