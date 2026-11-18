"""Words: furigana markup, readings, labels and duplicates."""

from __future__ import annotations

import copy
import re
from collections import defaultdict

from kanjibase.checks.engine import CheckContext, Fix, Rule, Severity, covered_by, rule
from kanjibase.domain import furigana
from kanjibase.domain.documents import VOCAB_LABELS, EntityType, word_home

#: How the sheets mark an irregular reading inside the meaning text.
IRREGULAR_NOTE = re.compile(r"nepravideln|irregular", re.IGNORECASE)
_NOTE_IN_PARENS = re.compile(r"\([^)]*\)")
_SENSE_SPLIT = re.compile(r"\s*[,;/]\s*")


def _dictionary_fix(item, candidates: dict[str, str], ctx: CheckContext | None = None, *, sure: bool = True) -> Fix | None:
    """Offer the dictionary's first (primary) reading; name the alternatives.

    Readings already listed under the same kanji are skipped — rewriting a typo
    into a word that exists would just create a duplicate (delete it instead).
    The fix is safe only when one reading is left and the caller is ``sure``.
    """
    taken: set[str] = set()
    if ctx is not None:
        for other in ctx.state.vocab_by_kanji.get(word_home(item.data) or "", []):
            if other.id != item.id:
                taken.add(furigana.katakana_to_hiragana(furigana.reading(other.data["tango"])))
    usable = {r: m for r, m in candidates.items() if r not in taken}
    if not usable:
        return None
    markup = next(iter(usable.values()))
    others = list(usable)[1:]
    label = f"Use {markup}" + (f" (also possible: {', '.join(others)})" if others else "")
    return Fix(label, EntityType.vocab, item.id, {**item.data, "tango": markup}, safe=sure and not others)


def _home_fix(item, ctx: CheckContext, *, safe: bool = True) -> Fix | None:
    """List a word under the kanji of its spelling, if exactly one has an entry
    and the word is not there already."""
    surface = furigana.strip(item.data["tango"])
    anchor = item.data.get("anchor")
    if anchor and anchor in surface:
        homes = [anchor]
    else:
        homes = [c for c in dict.fromkeys(furigana.kanji_in(surface)) if c in ctx.state.kanji_by_char and c != item.data.get("kanji")]
    if len(homes) != 1:
        return None
    reading = furigana.katakana_to_hiragana(furigana.reading(item.data["tango"]))
    for other in ctx.state.vocab_by_kanji.get(homes[0], []):
        if other.id == item.id:
            continue
        if furigana.strip(other.data["tango"]) == surface and furigana.katakana_to_hiragana(furigana.reading(other.data["tango"])) == reading:
            return None
    return Fix(f"List under {homes[0]}", EntityType.vocab, item.id, {**item.data, "kanji": homes[0], "anchor": None}, safe=safe)


def _parsed(item):
    return furigana.parse(item.data["tango"])


@rule(
    "furigana.syntax",
    title="Broken furigana markup",
    description="Unclosed or stray brackets, a reading with no character in front of it, or an empty reading. "
    "Broken markup shows raw brackets on cards.",
    severity=Severity.error,
    category="Furigana",
)
def furigana_syntax(r: Rule, ctx: CheckContext):
    for item in ctx.state.vocab:
        parsed = _parsed(item)
        for error in parsed.errors:
            fix = _dictionary_fix(item, ctx.reference.readings_of(parsed.surface), ctx)
            yield ctx.finding(r, EntityType.vocab, item.id, f"{item.data['tango']}: {error}", field="tango", fix=fix)


@rule(
    "furigana.width_mix",
    title="Mixed bracket widths",
    description="Half-width < > and full-width ＜ ＞ brackets both work, but mixing them in one word "
    "(大<だい＞) is almost always a typo.",
    severity=Severity.info,
    category="Furigana",
)
def furigana_width_mix(r: Rule, ctx: CheckContext):
    for item in ctx.state.vocab:
        tango = item.data["tango"]
        if re.search(r"[<>]", tango) and re.search(r"[＜＞]", tango):
            fixed = tango.replace("＜", "<").replace("＞", ">")
            yield ctx.finding(
                r,
                EntityType.vocab,
                item.id,
                f"{tango} mixes half- and full-width brackets.",
                field="tango",
                fix=Fix("Use half-width brackets", EntityType.vocab, item.id, {**item.data, "tango": fixed}),
            )


@rule(
    "furigana.missing",
    title="Kanji without a reading",
    description="Some kanji in the word have no furigana. The fix fills in the dictionary's primary reading "
    "and lists the alternatives.",
    severity=Severity.warning,
    category="Furigana",
)
def furigana_missing(r: Rule, ctx: CheckContext):
    for item in ctx.state.vocab:
        parsed = _parsed(item)
        if not parsed.ok:
            continue
        bare = [c for s in parsed.segments if s.ruby is None for c in s.base if furigana.is_kanji(c)]
        if not bare:
            continue
        fix = _dictionary_fix(item, ctx.reference.readings_of(parsed.surface), ctx)
        yield ctx.finding(
            r,
            EntityType.vocab,
            item.id,
            f"{''.join(dict.fromkeys(bare))} in {parsed.surface} has no reading.",
            field="tango",
            fix=fix,
        )


@rule(
    "furigana.not_kana",
    title="Reading is not kana",
    description="Furigana should be hiragana (or katakana for loan words).",
    severity=Severity.warning,
    category="Furigana",
)
def furigana_not_kana(r: Rule, ctx: CheckContext):
    for item in ctx.state.vocab:
        parsed = _parsed(item)
        for segment in parsed.segments:
            if segment.ruby and not furigana.is_kana(segment.ruby):
                yield ctx.finding(
                    r,
                    EntityType.vocab,
                    item.id,
                    f"Reading <{segment.ruby}> of {segment.base} contains non-kana characters.",
                    field="tango",
                    fix=_dictionary_fix(item, ctx.reference.readings_of(parsed.surface), ctx),
                )


@rule(
    "vocab.reading_unknown",
    title="Reading not in dictionary",
    description="JMdict knows this word but not with this reading. Often a typo in the furigana; sometimes a "
    "rare reading worth double-checking.",
    severity=Severity.warning,
    category="Readings",
    needs_reference=True,
)
def reading_unknown(r: Rule, ctx: CheckContext):
    for item in ctx.state.vocab:
        parsed = _parsed(item)
        if not parsed.ok or furigana.unannotated_kanji(item.data["tango"]):
            continue
        known = ctx.reference.readings_of(parsed.surface)
        reading = furigana.katakana_to_hiragana(parsed.reading)
        if known and reading not in known:
            options = ", ".join(known)
            # A valid reading can be missing from the dictionary: never replace it unasked.
            fix = _dictionary_fix(item, known, ctx, sure=False)
            hint ="" if fix else " The dictionary reading is already listed — this one is probably a stray duplicate."
            yield ctx.finding(
                r,
                EntityType.vocab,
                item.id,
                f"{parsed.surface} is read {reading} here; the dictionary has {options}.{hint}",
                field="tango",
                fix=fix,
            )


def _marked_irregular(data: dict) -> bool:
    if "fukisokuna" in data.get("labels", []):
        return True
    return any(IRREGULAR_NOTE.search(m) for m in data.get("meaning", {}).values())


@rule(
    "vocab.irregular_unlabeled",
    title="Irregular reading not labelled",
    description="Words whose reading does not split per kanji (<大人><おとな>, jukujikun) should carry the "
    "'fukisokuna' label so learners know not to derive it from the kanji.",
    severity=Severity.warning,
    category="Labels",
)
def irregular_unlabeled(r: Rule, ctx: CheckContext):
    for item in ctx.state.vocab:
        parsed = _parsed(item)
        if not parsed.ok or _marked_irregular(item.data):
            continue
        group = parsed.has_group
        by_dictionary = ctx.reference.is_irregular(parsed.surface, parsed.reading)
        if group or by_dictionary:
            fixed = copy.deepcopy(item.data)
            fixed["labels"] = [*fixed.get("labels", []), "fukisokuna"]
            reason = "uses a <group><reading>" if group else "has an irregular reading in the dictionary"
            yield ctx.finding(
                r,
                EntityType.vocab,
                item.id,
                f"{parsed.surface} ({parsed.reading}) {reason} but is not labelled fukisokuna.",
                field="labels",
                fix=Fix("Add label fukisokuna", EntityType.vocab, item.id, fixed),
            )


@rule(
    "vocab.label_unknown",
    title="Unknown label",
    description=f"Labels must be one of: {', '.join(VOCAB_LABELS)}.",
    severity=Severity.warning,
    category="Labels",
)
def label_unknown(r: Rule, ctx: CheckContext):
    for item in ctx.state.vocab:
        unknown = [label for label in item.data.get("labels", []) if label not in VOCAB_LABELS]
        if unknown:
            fixed = {**item.data, "labels": [label for label in item.data["labels"] if label in VOCAB_LABELS]}
            yield ctx.finding(
                r,
                EntityType.vocab,
                item.id,
                f"Unknown label(s): {', '.join(unknown)}.",
                field="labels",
                fix=Fix("Drop unknown labels", EntityType.vocab, item.id, fixed, safe=False),
            )


@rule(
    "vocab.kanji_absent",
    title="Word does not contain its kanji",
    description="A word is listed under a kanji it does not contain — usually filed under the wrong kanji.",
    severity=Severity.error,
    category="Structure",
)
def kanji_absent(r: Rule, ctx: CheckContext):
    for item in ctx.state.vocab:
        char = item.data.get("kanji")
        surface = furigana.strip(item.data["tango"])
        if char and char not in surface:
            if furigana.kanji_in(surface):
                fix = _home_fix(item, ctx)
            else:
                fix = Fix(f"Keep as kana word anchored to {char}", EntityType.vocab, item.id, {**item.data, "kanji": None, "anchor": char})
            yield ctx.finding(
                r,
                EntityType.vocab,
                item.id,
                f"{surface} is listed under {char} but does not contain it.",
                field="kanji",
                fix=fix,
            )


@rule(
    "vocab.kanji_required",
    title="Word with kanji has no kanji entry",
    description="The word is stored as written without kanji, but its spelling contains some. List it under "
    "one of them.",
    severity=Severity.error,
    category="Structure",
)
def kanji_required(r: Rule, ctx: CheckContext):
    for item in ctx.state.kana_words:
        surface = furigana.strip(item.data["tango"])
        if furigana.kanji_in(surface):
            yield ctx.finding(
                r,
                EntityType.vocab,
                item.id,
                f"{surface} contains kanji but is not listed under any.",
                field="kanji",
                fix=_home_fix(item, ctx),
            )


@rule(
    "vocab.kana_unanchored",
    title="Kana word without anchor",
    description="A word written without kanji and with no anchor kanji only reaches a pack when the build "
    "gathers all kana words. Add an anchor to teach it alongside a kanji.",
    severity=Severity.info,
    category="Structure",
)
def kana_unanchored(r: Rule, ctx: CheckContext):
    for item in ctx.state.kana_words:
        surface = furigana.strip(item.data["tango"])
        if not item.data.get("anchor") and not furigana.kanji_in(surface):
            yield ctx.finding(r, EntityType.vocab, item.id, f"{surface} has no anchor kanji.", field="anchor")


@rule(
    "vocab.orphan",
    title="Word under an undefined kanji",
    description="The kanji this word is listed under has no entry of its own.",
    severity=Severity.error,
    category="Structure",
)
def orphan(r: Rule, ctx: CheckContext):
    for char, words in ctx.state.vocab_by_kanji.items():
        if char not in ctx.state.kanji_by_char:
            for item in words:
                # The missing kanji may be the one to add, so moving the word is a judgement call.
                fix = _home_fix(item, ctx, safe=False)
                yield ctx.finding(r, EntityType.vocab, item.id, f"Kanji {char} is not defined.", field="kanji", fix=fix)


@rule(
    "vocab.duplicate",
    title="Duplicate word",
    description="The same word (spelling and reading) appears twice under one kanji or twice as a kana word — "
    "an error — or under several kanji, which is allowed but produces duplicate cards when the lessons are "
    "combined.",
    severity=Severity.error,
    category="Duplicates",
)
def duplicate(r: Rule, ctx: CheckContext):
    groups: dict[tuple[str, str], list] = defaultdict(list)
    for item in ctx.state.vocab:
        parsed = _parsed(item)
        groups[(parsed.surface, furigana.katakana_to_hiragana(parsed.reading))].append(item)
    for (surface, reading), items in groups.items():
        if len(items) < 2:
            continue
        by_kanji: dict[str, list] = defaultdict(list)
        for item in items:
            by_kanji[item.data.get("kanji") or ""].append(item)
        for char, same in by_kanji.items():
            for item in same[1:]:
                fix = None
                if not ctx.has_assets(item.id) and covered_by(item.data, same[0].data, same_text=_same_meaning):
                    fix = Fix(f"Delete this copy of {surface}", EntityType.vocab, item.id, None)
                yield ctx.finding(
                    r,
                    EntityType.vocab,
                    item.id,
                    f"{surface} ({reading}) is listed twice under {char}." if char else f"{surface} ({reading}) is listed twice as a kana word.",
                    related=[same[0].id],
                    fix=fix,
                )
        if len(by_kanji) > 1:
            first = items[0]
            others = sorted(by_kanji)
            yield ctx.finding(
                r,
                EntityType.vocab,
                first.id,
                f"{surface} ({reading}) is listed under {', '.join(others)}.",
                severity=Severity.info,
                related=[i.id for i in items[1:]],
            )


def normalise_meaning(text: str) -> tuple[str, ...]:
    """``"Vlak (osobní), vlak "`` -> ``("vlak",)`` — order and notes do not matter."""
    text = _NOTE_IN_PARENS.sub("", text.lower())
    senses = {s.strip(" .!") for s in _SENSE_SPLIT.split(text)}
    return tuple(sorted(s for s in senses if s))


def _same_meaning(a: str, b: str) -> bool:
    # The notes normalise_meaning drops are content, so text in parentheses must match too.
    return normalise_meaning(a) == normalise_meaning(b) and _NOTE_IN_PARENS.findall(a) == _NOTE_IN_PARENS.findall(b)


@rule(
    "vocab.duplicate_meaning",
    title="Different words, same translation",
    description="Two different words translate identically (電車 and 列車 both \"vlak\"). On a "
    "meaning→Japanese card the learner cannot tell which one is wanted; add a distinguishing note.",
    severity=Severity.warning,
    category="Duplicates",
)
def duplicate_meaning(r: Rule, ctx: CheckContext):
    # Only whole-translation matches are ambiguous: "alkohol (ze Západu)" vs "saké; alkohol" is fine,
    # the learner can tell them apart. Notes in parentheses distinguish, so they are part of the key.
    groups: dict[tuple, list] = defaultdict(list)
    for item in ctx.state.vocab:
        meaning = item.data.get("meaning", {}).get(ctx.language, "")
        senses = normalise_meaning(meaning)
        notes = tuple(sorted(" ".join(n.lower().split()) for n in _NOTE_IN_PARENS.findall(meaning)))
        key = (senses, notes)
        if senses:
            groups[key].append(item)
    for key, items in groups.items():
        surfaces = {furigana.strip(i.data["tango"]) for i in items}
        if len(surfaces) < 2:
            continue
        for item in items:
            others = sorted(surfaces - {furigana.strip(item.data["tango"])})
            yield ctx.finding(
                r,
                EntityType.vocab,
                item.id,
                f"\"{item.data['meaning'][ctx.language].strip()}\" is also the translation of {', '.join(others)}.",
                field=f"meaning.{ctx.language}",
                related=[i.id for i in items if i.id != item.id],
            )
