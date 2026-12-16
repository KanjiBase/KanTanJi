"""What kind of mistake a wrong answer is, and which kanji it falls on.

Pure functions, so the classifier can be tested on its own and the demo seed
can run the very same rules over made-up answers.

**Typed answers** (*Type the reading*, *Type the word*, a test's typed question)
are lined up against the form the grader compared them with, using the same
``diff_readings`` alignment the answer screen draws. Each wrong cell is then
read for what went wrong:

======================  ========================================  ==============
kind                    the cell                                  example
======================  ========================================  ==============
``blank``               nothing was typed
``dakuten``             differs only by ゛ or ゜                   かっこう / がっこう
``small_tsu``           っ left out, added, or another kana for it がくこう / がっこう
``small_kana``          ゃゅょぁぃぅぇぉ written large, or reverse  きやく / きゃく
``long_vowel``          a vowel (or ー) left out or added          とけ / とけい
``wrong_kana``          the right kana in the other script        てれび / テレビ
``other_reading``       a kanji given another of its readings     なまと / せいと
``wrong``               anything else
======================  ========================================  ==============

The other kinds look through the script: テ typed for で is still a missing
dakuten. A word written wholly in the other kana stays ``wrong_kana`` rather
than becoming ``wrong``, since every sound in it is right.

**Which kanji.** A word's ruby segments (``一<いち>年<ねん>生<せい>``) say which
part of the reading belongs to which kanji, so a wrong cell blames only the
kanji whose part it is: 一年生 read いちねんしょう blames 生, not 一 or 年.
Where the reading cannot be split that way (the answer was compared with a
synonym, or a test's model answer), every kanji of the word is blamed.

**Choice answers** name the word whose option was picked instead
(``confused_with``) and say how the two are related: ``shared_kanji``,
``same_reading`` or ``other_choice``. A wrong choice blames every kanji of the
word asked.

The kinds are tendencies, not verdicts: a slip of the finger can look exactly
like a missing dakuten. The statistics therefore always show examples next to
the counts, and the answer itself is stored so it can be classified again.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Iterable, Sequence

from app.models.deck import RubySegment
from app.services.kana import DiffCell, diff_readings, is_kanji, normalise_reading, to_hiragana

#: Every kind of mistake, in the order they are listed to people.
TYPED_KINDS = (
    "other_reading",
    "dakuten",
    "small_tsu",
    "long_vowel",
    "small_kana",
    "wrong_kana",
    "blank",
    "wrong",
)
#: Kinds that are a whole part of the answer done wrong on purpose, kept even
#: in an answer that is mostly wrong (see ``_collapse``).
_DELIBERATE = ("other_reading", "wrong_kana")
CHOICE_KINDS = ("shared_kanji", "same_reading", "other_choice")
MISTAKE_KINDS = TYPED_KINDS + CHOICE_KINDS

#: Small kana and the full-size kana they are mistaken for.
_SMALL = {
    "ゃ": "や",
    "ゅ": "ゆ",
    "ょ": "よ",
    "ぁ": "あ",
    "ぃ": "い",
    "ぅ": "う",
    "ぇ": "え",
    "ぉ": "お",
    "ゎ": "わ",
}

#: The vowel each kana ends in, for telling a lengthened vowel from a typo.
_VOWEL_ROWS = {
    "a": "あかさたなはまやらわがざだばぱぁゃゎ",
    "i": "いきしちにひみりぎじぢびぴぃ",
    "u": "うくすつぬふむゆるぐずづぶぷぅゅ",
    "e": "えけせてねへめれげぜでべぺぇ",
    "o": "おこそとのほもよろをごぞどぼぽぉょ",
}
_VOWEL = {char: vowel for vowel, chars in _VOWEL_ROWS.items() for char in chars}
_VOWEL_KANA = {"a": "あ", "i": "い", "u": "う", "e": "え", "o": "お"}


@dataclass
class Classified:
    """What was wrong with one answer. Empty lists when it was right."""

    mistakes: list[str] = field(default_factory=list)
    blamed: list[str] = field(default_factory=list)
    confused_with: str | None = None


def kanji_of(*texts: str | None) -> list[str]:
    """Every kanji in the texts, each once, in order of appearance."""
    seen: dict[str, None] = {}
    for text in texts:
        for char in text or "":
            if is_kanji(char):
                seen.setdefault(char, None)
    return list(seen)


def reading_forms(readings: Iterable[str]) -> set[str]:
    """A kanji's readings as a learner would type them for the kanji alone.

    ``い・きる`` (or ``い.きる``) → い and いきる, ``～がわ`` → がわ, katakana
    on'yomi in hiragana.
    """
    forms: set[str] = set()
    for reading in readings:
        if isinstance(reading, dict):  # KanjiBase's {"text", "significance"}
            reading = str(reading.get("text", ""))
        text = to_hiragana(reading).replace("～", "").replace("~", "").replace("-", "").strip()
        if not text:
            continue
        # The okurigana follow a dot: KanjiBase writes い・きる, others い.きる.
        text = text.replace("・", ".")
        stem, _, _ = text.partition(".")
        forms.add(normalise_reading(stem))
        forms.add(normalise_reading(text.replace(".", "")))
    forms.discard("")
    return forms


# -- typed answers -------------------------------------------------------------
def classify_typed(
    given: str,
    compared_with: str,
    credit: float,
    *,
    word: str = "",
    segments: Sequence[RubySegment] | None = None,
    readings: dict[str, list[str]] | None = None,
    extra_kanji: str = "",
) -> Classified:
    """Classify a typed answer the grader compared with ``compared_with``.

    ``segments`` (the word's ruby) let the mistake be pinned on one kanji; pass
    them only when ``compared_with`` is the word's own reading. ``readings``
    maps a kanji to all its readings, for ``other_reading``. ``extra_kanji`` is
    more text whose kanji count as the word's (a test's model answer).
    """
    if credit >= 1:
        return Classified()
    everything = kanji_of(word, extra_kanji)
    answer = normalise_reading(given)
    if not answer:
        return Classified(["blank"], everything)

    expected = normalise_reading(compared_with)
    _, cells = diff_readings(answer, expected)
    kinds = _cell_kinds(cells)

    owners = _segment_owners(segments, expected) if segments else None
    if owners is None:
        return Classified(_unique(kind for kind in _collapse(kinds, expected) if kind), everything)

    # Each cell belongs to a segment: matched, substituted and missing cells by
    # their position in the expected reading. An extra one sits between two
    # characters; it joins the next one's segment when that one is wrong too
    # (しょう typed for せい: the extra し belongs with 生), else the previous
    # one's (an extra ん after 年 belongs to 年).
    position_of: list[int | None] = []
    position = 0
    for cell in cells:
        if cell.status == "extra":
            position_of.append(None)
        else:
            position_of.append(position)
            position += 1
    cell_owner: list[int] = []
    for index, cell in enumerate(cells):
        at = position_of[index]
        if at is not None:
            cell_owner.append(owners[at])
            continue
        following = next(
            (j for j in range(index + 1, len(cells)) if position_of[j] is not None), None
        )
        preceding = next(
            (j for j in range(index - 1, -1, -1) if position_of[j] is not None), None
        )
        if following is not None and (cells[following].status != "match" or preceding is None):
            cell_owner.append(owners[position_of[following]])  # type: ignore[index]
        elif preceding is not None:
            cell_owner.append(owners[position_of[preceding]])  # type: ignore[index]
        else:
            cell_owner.append(0)

    assert segments is not None
    # A kanji's part read as one of its other readings: one mistake, not a
    # handful of wrong characters.
    for index, segment in enumerate(segments):
        chars = kanji_of(segment.text)
        # Only plain wrong characters: a missed sound change (がくこう for
        # がっこう, かわ for ～がわ) is that sound change, not another reading.
        if not chars or not any(
            kind == "wrong" and owner == index for kind, owner in zip(kinds, cell_owner)
        ):
            continue
        typed = "".join(
            cell.actual or ""
            for cell, owner in zip(cells, cell_owner)
            if owner == index and cell.actual
        )
        expected_part = normalise_reading(segment.ruby or segment.text)
        if typed and typed != expected_part and readings is not None and len(chars) == 1:
            # The readings are in hiragana; one typed in katakana is still one.
            if to_hiragana(typed) in reading_forms(readings.get(chars[0], [])):
                kinds = [
                    "other_reading" if owner == index and kind else kind
                    for kind, owner in zip(kinds, cell_owner)
                ]

    kinds = _collapse(kinds, expected)
    blamed = _unique(
        char
        for kind, owner in zip(kinds, cell_owner)
        if kind
        for char in kanji_of(segments[owner].text)
    )
    # A mistake in the kana around the kanji (the okurigana of 食べる) blames
    # nobody in particular, so it is put on the word's kanji as a whole.
    return Classified(_unique(kind for kind in kinds if kind), blamed or everything)


def _collapse(kinds: list[str | None], expected: str) -> list[str | None]:
    """An answer mostly wrong is just wrong.

    Reading single cells only makes sense for a near miss: in やま for がっこう
    the っ is not a "small っ" mistake, the whole answer is another word.
    Another reading of a kanji, and kana in the other script, are kept: the
    first is a whole part read wrong on purpose, the second gets every sound
    right (てれび for テレビ is not another word).
    """
    slips = sum(1 for kind in kinds if kind and kind not in _DELIBERATE)
    if slips * 2 <= len(expected):
        return kinds
    return ["wrong" if kind and kind not in _DELIBERATE else kind for kind in kinds]


def _cell_kinds(cells: list[DiffCell]) -> list[str | None]:
    """The kind of mistake per aligned cell; ``None`` for a matching one."""
    kinds: list[str | None] = []
    previous_expected: str | None = None
    previous_actual: str | None = None
    for cell in cells:
        if cell.status == "match":
            kinds.append(None)
        elif cell.status == "substitution":
            kinds.append(_substitution(cell.expected or "", cell.actual or ""))
        elif cell.status == "missing":
            kinds.append(_one_sided(cell.expected or "", previous_expected))
        else:
            kinds.append(_one_sided(cell.actual or "", previous_actual))
        if cell.expected:
            previous_expected = cell.expected
        if cell.actual:
            previous_actual = cell.actual
    return kinds


def _substitution(expected: str, actual: str) -> str:
    # The sound first, whatever the script: テ for で is a missing dakuten.
    expected, actual = to_hiragana(expected), to_hiragana(actual)
    if expected == actual:
        # The same kana, written in the other script.
        return "wrong_kana"
    if "っ" in (expected, actual):
        # っ for つ, or for the く of 学 in 学校 (がっこう): the doubled consonant.
        return "small_tsu"
    if _SMALL.get(expected) == actual or _SMALL.get(actual) == expected:
        return "small_kana"
    if _base(expected) == _base(actual):
        return "dakuten"
    return "wrong"


def _one_sided(char: str, before: str | None) -> str:
    """A character left out of, or added to, the answer (in either script)."""
    char, before = to_hiragana(char), to_hiragana(before) if before else before
    if char == "っ":
        return "small_tsu"
    if char in _SMALL:
        return "small_kana"
    if char == "ー":
        return "long_vowel"
    vowel = _VOWEL.get(before or "")
    if vowel and char in _VOWEL_KANA.values():
        # とけ(い), こう(う), おお: the vowel lengthens the sound before it.
        if (
            char == _VOWEL_KANA[vowel]
            or (vowel == "o" and char == "う")
            or (vowel == "e" and char == "い")
        ):
            return "long_vowel"
    return "wrong"


def _base(char: str) -> str:
    """The kana without ゛ or ゜: が → か, ぱ → は."""
    decomposed = unicodedata.normalize("NFD", char)
    return "".join(c for c in decomposed if c not in ("゙", "゚"))


def _segment_owners(segments: Sequence[RubySegment], expected: str) -> list[int] | None:
    """For each character of the reading, the index of its ruby segment.

    ``None`` when the segments do not spell out exactly that reading.
    """
    owners: list[int] = []
    for index, segment in enumerate(segments):
        part = normalise_reading(segment.ruby or segment.text)
        owners.extend([index] * len(part))
    spelled = "".join(normalise_reading(s.ruby or s.text) for s in segments)
    if spelled != expected or not owners:
        return None
    return owners


# -- choice answers ------------------------------------------------------------
def classify_choice(
    credit: float,
    *,
    word: str,
    reading: str = "",
    picked_word: str | None = None,
    picked_reading: str | None = None,
) -> Classified:
    """Classify a multiple-choice answer.

    ``picked_word`` is the word whose option was chosen instead, when it is
    known (a test's options are just text, so it is not).
    """
    if credit >= 1:
        return Classified()
    blamed = kanji_of(word)
    if not picked_word:
        return Classified(["other_choice"], blamed)
    if set(kanji_of(word)) & set(kanji_of(picked_word)):
        kind = "shared_kanji"
    elif reading and picked_reading and _sound(reading) == _sound(picked_reading):
        kind = "same_reading"
    else:
        kind = "other_choice"
    return Classified([kind], blamed, picked_word)


def _sound(reading: str) -> str:
    """A reading as it sounds: the script does not matter for sounding alike."""
    return to_hiragana(normalise_reading(reading))


def _unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))
