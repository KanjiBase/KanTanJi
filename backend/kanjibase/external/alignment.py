"""Putting a word's reading over each of its kanji.

A word often comes with its reading as a whole (``自分`` + ``じぶん``). The kana
between kanji anchor the reading; a run of kanji then takes the dictionary's
split when it knows the run, or else the only way the kanji's own readings
(KANJIDIC: on, kun, with rendaku and a small っ) cover it exactly. Used by the
Genki import here, and by KanTanJi for the words of a learner's own decks.
"""

from __future__ import annotations

import re
from functools import lru_cache

from kanjibase.domain import furigana
from kanjibase.external.reference import ReferenceData

_RUNS = re.compile(r"[一-龯㐀-䶿々〆〇]+|[^一-龯㐀-䶿々〆〇]+")

#: A sound voiced when it starts the second part of a compound (rendaku).
_VOICED = dict(zip("かきくけこさしすせそたちつてとはひふへほ", "がぎぐげござじずぜぞだぢづでどばびぶべぼ", strict=True))
_HALF_VOICED = dict(zip("はひふへほ", "ぱぴぷぺぽ", strict=True))
#: Endings that turn into a small っ before the next kanji (学 がく + 校 こう: がっこう).
_GEMINATING = set("つくちき")
#: The most ways of reading a run that are tried before it is left whole.
_MAX_TRIES = 2000
#: Longer than any word: a sentence or a whole field is not aligned.
_LONGEST_SURFACE, _LONGEST_READING = 64, 128


def align_markup(surface: str, reading: str, reference: ReferenceData) -> tuple[str | None, bool]:
    """Furigana markup for a word the dictionary does not list whole.

    The kana between kanji anchor the reading (``宝くじに当たる`` +
    ``たからくじにあたる`` -> 宝 = たから, 当 = あ); each kanji run then takes the
    dictionary's split if it knows the run, one reading per character for a
    single kanji, the only split its kanji's readings allow, or one reading
    over the run. Returns ``(markup, sure)``; ``sure`` is ``False`` when a run
    was split by the kanji's readings or had to be read as a whole. ``None``
    when the kana do not line up.
    """
    reading = furigana.katakana_to_hiragana(reading)
    if len(surface) > _LONGEST_SURFACE or len(reading) > _LONGEST_READING:
        return None, False
    runs = _RUNS.findall(surface)
    rubies = _kanji_readings(runs, reading)
    if rubies is None:
        return None, False
    parts, sure, groups = [], True, iter(rubies)
    for run in runs:
        if not furigana.is_kanji(run[0]):
            parts.append(run)
            continue
        ruby = next(groups)
        known = reference.readings_of(run).get(ruby)
        split = None if known is not None or len(run) == 1 else split_by_kanji(run, ruby, reference)
        if known is not None:
            parts.append(known)
        elif len(run) == 1:
            parts.append(f"{run}<{ruby}>")
        elif split is not None:
            parts.append("".join(f"{char}<{part}>" for char, part in zip(run, split, strict=True)))
            sure = False
        else:
            parts.append(f"<{run}><{ruby}>")
            sure = False
    return "".join(parts), sure


def _kanji_readings(runs: list[str], reading: str) -> list[str] | None:
    """The part of the reading over each run of kanji, the kana between them
    anchoring it, each run taking as little as it can. Every place is tried
    once for every run, so a long or odd word costs no more than its length."""
    failed: set[tuple[int, int]] = set()

    def from_here(index: int, start: int) -> list[str] | None:
        if index == len(runs):
            return [] if start == len(reading) else None
        if (index, start) in failed:
            return None
        run = runs[index]
        if furigana.is_kanji(run[0]):
            for end in range(start + 1, len(reading) + 1):
                rest = from_here(index + 1, end)
                if rest is not None:
                    return [reading[start:end], *rest]
        else:
            kana = furigana.katakana_to_hiragana(run)
            if reading.startswith(kana, start):
                rest = from_here(index + 1, start + len(kana))
                if rest is not None:
                    return rest
        failed.add((index, start))
        return None

    return from_here(0, 0)


def split_by_kanji(run: str, ruby: str, reference: ReferenceData) -> list[str] | None:
    """The reading of each kanji of ``run``, when their readings cover ``ruby``
    in exactly one way; ``None`` when in none or in several."""
    if "々" in run or any(char not in reference.kanjidic for char in run):
        return None
    options = [_readings(char, reference, first=place == 0, last=place == len(run) - 1) for place, char in enumerate(run)]
    found: set[tuple[str, ...]] = set()
    tries = 0

    def cover(place: int, start: int, taken: tuple[str, ...]) -> None:
        nonlocal tries
        tries += 1
        if len(found) > 1 or tries > _MAX_TRIES:
            return
        if place == len(run):
            if start == len(ruby):
                found.add(taken)
            return
        for option in options[place]:
            if ruby.startswith(option, start):
                cover(place + 1, start + len(option), (*taken, option))

    cover(0, 0, ())
    return list(next(iter(found))) if len(found) == 1 and tries <= _MAX_TRIES else None


def _readings(char: str, reference: ReferenceData, *, first: bool, last: bool) -> frozenset[str]:
    entry = reference.kanjidic[char]
    return _variants(tuple(entry.get("on", [])), tuple(entry.get("kun", [])), first, last)


@lru_cache(maxsize=4096)
def _variants(on: tuple[str, ...], kun: tuple[str, ...], first: bool, last: bool) -> frozenset[str]:
    """A kanji's readings as they can sound inside a word: the stem of a kun
    reading (あ・がる: あ, あがる), voiced after the first kanji, with a small っ
    before the next one."""
    plain = {furigana.katakana_to_hiragana(reading).strip("-") for reading in on}
    for reading in kun:
        stem, _, ending = reading.strip("-").partition("・")
        plain.update({stem, stem + ending})
    plain.discard("")
    sounds = set(plain)
    if not first:
        for reading in plain:
            for table in (_VOICED, _HALF_VOICED):
                if reading[0] in table:
                    sounds.add(table[reading[0]] + reading[1:])
    if not last:
        sounds.update(reading[:-1] + "っ" for reading in list(sounds) if len(reading) > 1 and reading[-1] in _GEMINATING)
    return frozenset(sounds)
