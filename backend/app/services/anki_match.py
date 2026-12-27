"""Telling which word or kanji an Anki note is about.

KanTanJi's own packs give each note an id made of its content (``星kanji``,
``星.流星tango``, with ``-rev`` for the reverse card), which KanjiBase still
keeps. That settles it, also for a pack that is old or was rearranged. The note
*type* settles nothing: its id is shared with decks that have nothing to do
with KanTanJi. Any other note is matched by its text, as an imported file is.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from itertools import groupby
from typing import Any, Literal, NamedTuple

from app.services.anki_package import Note, NoteType, Text
from app.services.furigana import parse_tango, reading_of, surface_of
from app.services.kana import contains_kanji, is_kanji, normalise_reading, to_hiragana
from app.services.text_analyzer import spellings_of

#: A note longer than this is a phrase, which is not something to practise as a word.
MAX_WORD = 16
#: A word or a reading longer than this is not taken apart.
_LONGEST = 64
#: As many notes say which field is what.
_SAMPLE = 500

_REVERSE = "-rev"
_KANA = r"ぁ-ゖァ-ヺー・ヽヾゝゞ"
_KANA_ONLY = re.compile(rf"^[{_KANA}\s]+$")
_JAPANESE = re.compile(rf"[{_KANA}㐀-䶿一-鿿豈-﫿々]")
_LATIN = re.compile(r"[A-Za-zÀ-ɏ]")
_PHRASE = re.compile(r"[。．？！?!]")
#: ``調子 (ちょうし)`` and ``演奏. えんそう``. One kana is an ending: ``大変(な)``.
_READING_AFTER = re.compile(rf"^(\S+?)(?:\s*[(（]([{_KANA}]{{2,}})[)）]|[.．]?\s+([{_KANA}]{{2,}}))$")
#: Between the spellings of one word.
_SEVERAL = re.compile(r"[,、;；/／]")
#: Whatever else is said in brackets: ``いい (irregular conjugation)``.
_REMARK = re.compile(r"\s*[(（][^()（）]*[)）]")
#: Anki's own furigana: ``女[じょ] 中[ちゅう]``.
_ANKI_RUBY = re.compile(rf"\s?([^\s\[\]]+)\[([{_KANA}]+)\]")
#: The reading, and then what it means: ``ほとんど mostly; nearly``.
_READING_FIRST = re.compile(rf"^([{_KANA}]+)[\s:：,;–-]+(\S.*)$")
_EDGES = "～~〜…・ 　"


class Roles(NamedTuple):
    """Which field of a note type is what; ``None`` for one it does not have."""

    word: str | None
    reading: str | None
    meaning: str | None


@dataclass(frozen=True)
class KnownWord:
    """A word as KanjiBase has it."""

    id: str
    tango: str
    surface: str
    reading: str
    meanings: dict[str, str] = field(hash=False)
    labels: tuple[str, ...]


@dataclass(frozen=True)
class OwnWord:
    """A word as the note has it; without a reading or a meaning where it gives none."""

    tango: str
    surface: str
    reading: str
    meaning: str


#: ``known``: KanjiBase has it. ``unsure``: one of several, or read otherwise there.
#: ``own``: the learner's own word. ``incomplete``: it lacks a reading or a meaning.
#: ``phrase``, ``blank`` and ``other`` are nothing to practise as a word.
State = Literal["known", "kanji", "unsure", "own", "incomplete", "phrase", "blank", "other"]


@dataclass(frozen=True)
class Match:
    state: State
    known: KnownWord | None = None
    kanji: str = ""
    own: OwnWord | None = None
    candidates: tuple[KnownWord, ...] = ()
    #: Whether the whole note asks for the word; ``None``: each card says for itself.
    reverse: bool | None = None


class KanjiBaseWords:
    """All words of KanjiBase, to be found by the id a pack gave them or by their text."""

    def __init__(self, export: dict[str, Any]) -> None:
        texts: dict[str, dict[str, str]] = defaultdict(dict)
        for one in export.get("translation", []):
            if one.get("target_type") == "vocab" and one.get("meaning"):
                texts[one["target_id"]][one["lang"]] = one["meaning"]
        self.kanji = {one["char"] for one in export.get("kanji", [])}
        self._by_pack_id: dict[str, KnownWord] = {}
        self._by_id: dict[str, KnownWord] = {}
        self._by_surface: dict[str, dict[str, KnownWord]] = defaultdict(dict)
        # A word is listed under each of its kanji: the first one's stands for it.
        entries = sorted(export.get("vocab", []), key=lambda one: (_place_of_home(one), one["id"]))
        for one in entries:
            segments = parse_tango(one["tango"])
            word = KnownWord(
                id=one["id"], tango=one["tango"], surface=surface_of(segments), reading=reading_of(segments),
                meanings={**(one.get("meaning") or {}), **texts.get(one["id"], {})},
                labels=tuple(dict.fromkeys([*(one.get("labels") or []), *(one.get("tags") or [])])),
            )
            self._by_id[word.id] = word
            if one.get("anki_guid"):
                self._by_pack_id.setdefault(one["anki_guid"], word)
            for surface, reading, _ in spellings_of(segments):
                self._by_surface[_plain(surface)].setdefault(_kana(reading), word)

    def __len__(self) -> int:
        return len(self._by_id)

    def of_id(self, entity_id: str) -> KnownWord | None:
        return self._by_id.get(entity_id)

    def of_pack(self, pack_id: str) -> KnownWord | None:
        return self._by_pack_id.get(pack_id)

    def written(self, surface: str) -> dict[str, KnownWord]:
        """The words written this way, by how they are read."""
        return self._by_surface.get(_plain(surface), {})


def _place_of_home(entry: dict[str, Any]) -> int:
    place = surface_of(parse_tango(entry["tango"])).find(entry.get("kanji") or "\0")
    return place if place >= 0 else len(entry["tango"])


#: A word's readings in a dictionary, each with the word in furigana markup.
Dictionary = Callable[[str], dict[str, str]]


def match_note(note: Note, roles: Roles, words: KanjiBaseWords, dictionary: Dictionary) -> Match:
    pack = _pack_id(note)
    if pack is not None:
        by_id = _match_pack(*pack, words)
        if by_id is not None:
            return by_id
    if not any(text.lines for text in note.fields.values()):
        return Match("blank")
    own = own_word(note, roles)
    if own is None or not _JAPANESE.search(own.surface):
        return Match("other")
    if _PHRASE.search(own.surface) or len(own.surface) > MAX_WORD:
        return Match("phrase", own=own)

    found = words.written(own.surface)
    if own.reading and _kana(own.reading) in found:
        return Match("known", known=found[_kana(own.reading)], own=own)
    if len(found) == 1 and not own.reading:
        return Match("known", known=next(iter(found.values())), own=own)
    if found:
        return Match("unsure", own=own, candidates=tuple(found.values()))
    if own.reading and own.meaning:
        return Match("own", own=own)
    if len(own.surface) == 1 and is_kanji(own.surface):
        return Match("kanji", kanji=own.surface, own=own)
    readings = {} if own.reading else dictionary(own.surface)
    if own.meaning and len(readings) == 1:
        [(reading, tango)] = readings.items()
        return Match("own", own=replace(own, tango=tango, reading=reading))
    return Match("incomplete", own=own)


def _pack_id(note: Note) -> tuple[str, bool] | None:
    """The id one of KanTanJi's packs gave the note, and whether it is the reverse card.

    It is the note's own id, and repeated in a field, which a copied or
    re-imported note keeps when it gets a new id.
    """
    for value in (note.guid, *(text.flat for name, text in note.fields.items() if name.upper() == "UID")):
        base = value.removesuffix(_REVERSE)
        if base.endswith(("tango", "kanji")) or (len(base) == 1 and is_kanji(base)):
            return base, value != base
    return None


def _match_pack(base: str, reverse: bool, words: KanjiBaseWords) -> Match | None:
    known = words.of_pack(base)
    if known is not None:
        return Match("known", known=known, reverse=reverse)
    # The first packs named a kanji by itself alone.
    char = base.removesuffix("kanji")
    if len(char) == 1 and is_kanji(char):
        return Match("kanji", kanji=char, reverse=reverse)
    # Since reworded in KanjiBase: the word is in the id, after its kanji.
    if base.endswith("tango"):
        found = words.written(base.removesuffix("tango").split(".", 1)[-1])
        if len(found) == 1:
            return Match("known", known=next(iter(found.values())), reverse=reverse)
        if found:
            return Match("unsure", candidates=tuple(found.values()), reverse=reverse)
    return None


# -- which field is what -----------------------------------------------------
def guess_roles(kind: NoteType, notes: Iterable[Note]) -> Roles:
    """Read off the first notes themselves: names of fields are in any language."""
    japanese: Counter[str] = Counter()
    readings: Counter[str] = Counter()
    latin: Counter[str] = Counter()
    count = 0
    for note in notes:
        if not any(text.lines for text in note.fields.values()):
            continue
        count += 1
        if count > _SAMPLE:
            break
        for name, text in note.fields.items():
            first = text.lines[0] if text.lines else ""
            if _JAPANESE.search(first) and not _LATIN.search(first):
                japanese[name] += 2 if contains_kanji(first) else 1
            if first and (_KANA_ONLY.match(first) or _ANKI_RUBY.search(first)):
                readings[name] += 1
            if _LATIN.search(text.flat) and "://" not in text.flat and "#Intent" not in text.flat:
                latin[name] += 1
    if count == 0:
        return Roles(None, None, None)
    count = min(count, _SAMPLE)

    def best(scores: Counter[str], *taken: str | None) -> str | None:
        """The first of the fields that nearly all notes have so."""
        offered = [name for name in kind.fields if name not in taken and scores[name] >= count / 2]
        top = max((scores[name] for name in offered), default=0)
        return next((name for name in offered if scores[name] >= 0.9 * top), None)

    word = best(japanese)
    reading = best(readings, word)
    return Roles(word, reading, best(latin, word, reading))


def skill_of(front: set[str], roles: Roles) -> Literal["meaning", "recall"]:
    """What a card trains: one that shows the word asks what it means, one that shows only the meaning asks for the word."""
    if roles.meaning in front and not front & {roles.word, roles.reading}:
        return "recall"
    return "meaning"


# -- the word in a note ------------------------------------------------------
def own_word(note: Note, roles: Roles) -> OwnWord | None:
    text = note.fields.get(roles.word or "", Text())
    if not text.lines:
        return None
    shown = _SEVERAL.split(text.lines[0])[0].strip()
    meanings = list(note.fields.get(roles.meaning or "", Text()).lines)
    reading = note.fields.get(roles.reading or "", Text())
    first = _SEVERAL.split(_REMARK.sub("", reading.lines[0]))[0] if reading.lines else ""

    if "<" in text.marked:
        tango = text.marked
    elif _ANKI_RUBY.search(shown):
        tango = _from_anki(shown)
    elif _ANKI_RUBY.search(first):
        tango = _from_anki(first)
    elif _KANA_ONLY.match(first):
        tango = markup(_REMARK.sub("", shown), _joined(first))
    elif contains_kanji(shown) and (match := _with_reading(shown)):
        tango = markup(*match)
    else:
        tango = _REMARK.sub("", shown)
        if contains_kanji(tango) and meanings and _KANA_ONLY.match(meanings[0]):
            tango = markup(tango, _joined(meanings.pop(0)))
        elif contains_kanji(tango) and meanings and (match := _READING_FIRST.match(meanings[0])):
            tango = markup(tango, match[1])
            meanings[0] = match[2]
    tango = tango.strip(_EDGES) or tango
    segments = parse_tango(tango)
    surface, read = surface_of(segments), reading_of(segments)
    return OwnWord(
        tango=tango, surface=surface, reading="" if contains_kanji(read) else read, meaning="; ".join(meanings)[:500]
    )


def _with_reading(shown: str) -> tuple[str, str] | None:
    """A word and the reading written after it, remarks behind that aside."""
    for text in (shown, _REMARK.sub("", shown)):
        if match := _READING_AFTER.match(text):
            return match[1], match[2] or match[3]
    return None


def markup(surface: str, reading: str) -> str:
    """The app's furigana markup, each reading on its kanji: ``空<あ>き家<や>``.

    The kana in the word are found in its reading. Where they are not, the
    word is given back as it is: a reading that does not fit says nothing.
    """
    if max(len(surface), len(reading)) > _LONGEST:
        return surface
    runs = [(kanji, "".join(chars)) for kanji, chars in groupby(surface, key=_takes_reading)]
    ends = _aligned(runs, to_hiragana(reading))
    if ends is None or not any(kanji for kanji, _ in runs):
        return surface
    parts = []
    for (kanji, text), start, end in zip(runs, [0, *ends], ends):
        if not kanji:
            parts.append(text)
            continue
        # A run with a repetition mark is not all kanji to the parser: a group says it is one.
        base = text if all(map(is_kanji, text)) else f"<{text}>"
        parts.append(f"{base}<{reading[start:end]}>")
    return "".join(parts)


def _aligned(runs: list[tuple[bool, str]], reading: str) -> list[int] | None:
    """Where each run ends in the reading, kanji taking as little as they can.

    Every place is tried once for every run. A regular expression would try
    all their combinations, of which a made-up word can have any number.
    """
    failed: set[tuple[int, int]] = set()

    def ends_from(index: int, start: int) -> list[int] | None:
        if index == len(runs):
            return [] if start == len(reading) else None
        if (index, start) in failed:
            return None
        kanji, text = runs[index]
        if kanji:
            offered = range(start + 1, len(reading) + 1)
        else:
            fits = reading.startswith(to_hiragana(text), start)
            offered = range(start + len(text), start + len(text) + 1) if fits else range(0)
        for end in offered:
            rest = ends_from(index + 1, end)
            if rest is not None:
                return [end, *rest]
        failed.add((index, start))
        return None

    return ends_from(0, 0)


def _takes_reading(char: str) -> bool:
    return is_kanji(char) or char == "々"


def field_markup(text: Text) -> str:
    """A field as the app's markup, a line each: its ``<ruby>`` and Anki's
    ``漢字[かんじ]`` as ``漢字<かんじ>``, the rest of its text as it was."""
    return "\n".join(_ANKI_RUBY.sub(lambda match: _bracketed(match[1], match[2]), line) for line in text.marked_lines)


def _from_anki(text: str) -> str:
    return _ANKI_RUBY.sub(lambda match: _bracketed(match[1], match[2]), text).replace(" ", "")


def _bracketed(base: str, reading: str) -> str:
    whole = markup(base, reading)
    if whole != base or not contains_kanji(base):
        return whole
    # Only the end is read so, as in ``お茶[ちゃ]``.
    at = next(index for index, char in enumerate(base) if _takes_reading(char))
    return base[:at] + markup(base[at:], reading)


def _joined(kana: str) -> str:
    return "".join(kana.split())


def _plain(surface: str) -> str:
    return surface.strip(_EDGES)


def _kana(reading: str) -> str:
    return to_hiragana(normalise_reading(reading.strip(_EDGES)))
