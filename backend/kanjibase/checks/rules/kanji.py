"""Kanji entries: readings against KANJIDIC2, script, radicals, duplicates."""

from __future__ import annotations

import copy
from collections import defaultdict

from kanjibase.checks.engine import CheckContext, Fix, Rule, Severity, covered_by, rule
from kanjibase.domain import furigana
from kanjibase.domain.documents import EntityType, reading_texts, readings_of

_DECOR = str.maketrans("", "", "-～~〜")


def normalise_reading(reading: str) -> str:
    """``"ひと・つ"``, ``"ひと-"``, ``"ひと～"`` -> comparable forms."""
    return reading.translate(_DECOR).strip()


def _dictionary_kun(entry: dict) -> list[str]:
    # KANJIDIC marks prefixes/suffixes with "-"; the sheets use "～".
    return [k.replace("-", "～") for k in entry.get("kun", [])]


@rule(
    "kanji.duplicate",
    title="Kanji defined twice",
    description="Two entries for the same character. Merge them.",
    severity=Severity.error,
    category="Duplicates",
)
def duplicate(r: Rule, ctx: CheckContext):
    by_char: dict[str, list] = defaultdict(list)
    for item in ctx.state.kanji:
        by_char[item.data["char"]].append(item)
    for char, items in by_char.items():
        for item in items[1:]:
            fix = None
            if not ctx.has_assets(item.id) and covered_by(item.data, items[0].data, same_text=_same_text):
                fix = Fix(f"Delete this copy of {char}", EntityType.kanji, item.id, None)
            yield ctx.finding(r, EntityType.kanji, item.id, f"{char} is defined more than once.", related=[items[0].id], fix=fix)


def _same_text(a: str, b: str) -> bool:
    return a.strip().lower() == b.strip().lower()


@rule(
    "kanji.not_a_kanji",
    title="Not a kanji",
    description="The character is not a CJK ideograph.",
    severity=Severity.error,
    category="Structure",
)
def not_a_kanji(r: Rule, ctx: CheckContext):
    for item in ctx.state.kanji:
        if not furigana.is_kanji(item.data["char"]):
            yield ctx.finding(r, EntityType.kanji, item.id, f"'{item.data['char']}' is not a kanji.", field="char")


@rule(
    "kanji.no_words",
    title="Kanji without words",
    description="No word is listed under the kanji, neither written with it nor anchored to it. "
    "Its cards and study sheets would have nothing to practise it with.",
    severity=Severity.error,
    category="Structure",
)
def no_words(r: Rule, ctx: CheckContext):
    for item in ctx.state.kanji:
        if not ctx.state.vocab_by_kanji.get(item.data["char"]):
            yield ctx.finding(r, EntityType.kanji, item.id, f"{item.data['char']} has no words.")


@rule(
    "kanji.one_word",
    title="Kanji with only one word",
    description="Only one word is listed under the kanji (written with it or anchored to it). One word is "
    "thin practice and usually shows a single reading; add another. Kanji with no words are reported "
    "separately.",
    severity=Severity.warning,
    category="Structure",
)
def one_word(r: Rule, ctx: CheckContext):
    for item in ctx.state.kanji:
        words = ctx.state.vocab_by_kanji.get(item.data["char"], [])
        if len(words) == 1:
            yield ctx.finding(
                r, EntityType.kanji, item.id, f"{item.data['char']} has only one word.", related=[words[0].id]
            )


@rule(
    "kanji.reading_script",
    title="Reading in the wrong script",
    description="On'yomi are written in katakana, kun'yomi in hiragana.",
    severity=Severity.warning,
    category="Readings",
)
def reading_script(r: Rule, ctx: CheckContext):
    for item in ctx.state.kanji:
        fixed = {**copy.deepcopy(item.data), "onyomi": readings_of(item.data, "onyomi"), "kunyomi": readings_of(item.data, "kunyomi")}
        problems = []
        for i, reading in enumerate(reading_texts(item.data, "onyomi")):
            core = normalise_reading(reading).replace("・", "")
            if core and furigana.is_hiragana(core):
                problems.append(f"on'yomi {reading} is in hiragana")
                fixed["onyomi"][i] = {**fixed["onyomi"][i], "text": furigana.hiragana_to_katakana(reading)}
        for i, reading in enumerate(reading_texts(item.data, "kunyomi")):
            core = normalise_reading(reading).replace("・", "")
            if core and furigana.is_katakana(core):
                problems.append(f"kun'yomi {reading} is in katakana")
                fixed["kunyomi"][i] = {**fixed["kunyomi"][i], "text": furigana.katakana_to_hiragana(reading)}
        if problems:
            yield ctx.finding(
                r,
                EntityType.kanji,
                item.id,
                "; ".join(problems).capitalize() + ".",
                field="onyomi" if "on'yomi" in problems[0] else "kunyomi",
                fix=Fix("Convert script", EntityType.kanji, item.id, fixed),
            )


@rule(
    "kanji.reading_dots",
    title="Malformed okurigana marker",
    description="A kun'yomi may contain at most one ・ separating the stem from the okurigana (ひと・つ).",
    severity=Severity.warning,
    category="Readings",
)
def reading_dots(r: Rule, ctx: CheckContext):
    for item in ctx.state.kanji:
        for index, reading in enumerate(reading_texts(item.data, "kunyomi")):
            if reading.count("・") > 1:
                fix = None
                # KANJIDIC knows where the stem ends when the letters are the same.
                plain = normalise_reading(reading).replace("・", "")
                for known in ctx.reference.kanjidic.get(item.data["char"], {}).get("kun", []):
                    if normalise_reading(known).replace("・", "") == plain and known.count("・") == 1:
                        fixed = {**copy.deepcopy(item.data), "kunyomi": readings_of(item.data, "kunyomi")}
                        text = known.replace("-", "～")
                        fixed["kunyomi"][index] = {**fixed["kunyomi"][index], "text": text}
                        fix = Fix(f"Use {text}", EntityType.kanji, item.id, fixed)
                        break
                yield ctx.finding(r, EntityType.kanji, item.id, f"Kun'yomi {reading} has more than one ・.", field="kunyomi", fix=fix)


@rule(
    "kanji.readings_missing",
    title="No readings",
    description="The kanji has neither on'yomi nor kun'yomi. The fix copies them from KANJIDIC2.",
    severity=Severity.warning,
    category="Readings",
    needs_reference=True,
)
def readings_missing(r: Rule, ctx: CheckContext):
    for item in ctx.state.kanji:
        if item.data.get("onyomi") or item.data.get("kunyomi"):
            continue
        entry = ctx.reference.kanjidic.get(item.data["char"])
        fix = None
        if entry and (entry["on"] or entry["kun"]):
            fixed = {
                **item.data,
                "onyomi": [{"text": x, "significance": 0} for x in entry["on"]],
                "kunyomi": [{"text": x, "significance": 0} for x in _dictionary_kun(entry)],
            }
            fix = Fix("Fill readings from KANJIDIC2", EntityType.kanji, item.id, fixed)
        yield ctx.finding(r, EntityType.kanji, item.id, f"{item.data['char']} has no readings.", fix=fix)


@rule(
    "kanji.reading_unknown",
    title="Reading not in KANJIDIC2",
    description="A listed reading is not one KANJIDIC2 knows for this kanji — usually a typo, sometimes a "
    "reading that only occurs in one word.",
    severity=Severity.warning,
    category="Readings",
    needs_reference=True,
)
def reading_unknown(r: Rule, ctx: CheckContext):
    for item in ctx.state.kanji:
        entry = ctx.reference.kanjidic.get(item.data["char"])
        if not entry:
            continue
        on = {normalise_reading(x) for x in entry["on"]}
        kun = {normalise_reading(x) for x in entry["kun"]}
        # Sheets sometimes list just the stem (ひと for ひと・つ).
        kun_stems = {k.split("・")[0] for k in kun}
        for reading in reading_texts(item.data, "onyomi"):
            if normalise_reading(reading) not in on:
                yield ctx.finding(
                    r,
                    EntityType.kanji,
                    item.id,
                    f"On'yomi {reading} of {item.data['char']} is not in KANJIDIC2 ({'、'.join(entry['on']) or '—'}).",
                    field="onyomi",
                )
        for reading in reading_texts(item.data, "kunyomi"):
            norm = normalise_reading(reading)
            if norm not in kun and norm not in kun_stems:
                yield ctx.finding(
                    r,
                    EntityType.kanji,
                    item.id,
                    f"Kun'yomi {reading} of {item.data['char']} is not in KANJIDIC2 "
                    f"({'、'.join(_dictionary_kun(entry)) or '—'}).",
                    field="kunyomi",
                )


@rule(
    "kanji.radical_unknown",
    title="No radical",
    description="The radical is assigned automatically from KANJIDIC2. This kanji is not in KANJIDIC2 and has "
    "no radical set by hand.",
    severity=Severity.info,
    category="Radicals",
    needs_reference=True,
)
def radical_unknown(r: Rule, ctx: CheckContext):
    for item in ctx.state.kanji:
        char = item.data["char"]
        if furigana.is_kanji(char) and ctx.reference.radical_of(char, item.data.get("radical")) is None:
            yield ctx.finding(r, EntityType.kanji, item.id, f"No radical known for {char}.", field="radical")


@rule(
    "kanji.radical_override",
    title="Radical differs from KANJIDIC2",
    description="A hand-set radical overrides the classical one from KANJIDIC2. Fine when intended (some "
    "textbooks use a different radical); the fix removes the override.",
    severity=Severity.info,
    category="Radicals",
    needs_reference=True,
)
def radical_override(r: Rule, ctx: CheckContext):
    for item in ctx.state.kanji:
        override = item.data.get("radical")
        classical = ctx.reference.kanjidic.get(item.data["char"], {}).get("rad")
        if override and classical and override != classical:
            yield ctx.finding(
                r,
                EntityType.kanji,
                item.id,
                f"Radical set to {override}; KANJIDIC2 says {classical}.",
                field="radical",
                fix=Fix("Use KANJIDIC2 radical", EntityType.kanji, item.id, {**item.data, "radical": None}, safe=False),
            )
