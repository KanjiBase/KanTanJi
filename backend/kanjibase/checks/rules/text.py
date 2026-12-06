"""Formatting of meanings and other free text."""

from __future__ import annotations

import copy
import re

from kanjibase.checks.engine import CheckContext, Fix, Rule, Severity, rule
from kanjibase.domain.documents import EntityType

_SPACES = re.compile(r"\s{2,}")


def _meanings(ctx: CheckContext):
    for entity_type, items in ((EntityType.kanji, ctx.state.kanji), (EntityType.vocab, ctx.state.vocab)):
        for item in items:
            for lang, text in item.data.get("meaning", {}).items():
                yield entity_type, item, lang, text


def _with_meaning(data: dict, lang: str, text: str) -> dict:
    fixed = copy.deepcopy(data)
    fixed["meaning"][lang] = text
    return fixed


@rule(
    "text.capitalized",
    title="Meaning starts with a capital letter",
    description="Translations are written in lower case (\"vlak\", not \"Vlak\") so cards and lists look uniform. "
    "Words are flagged only when most words under a kanji are capitalised; a single capitalised word is likely "
    "a name or a place. Proper nouns are the exception — dismiss those.",
    severity=Severity.warning,
    category="Formatting",
)
def capitalized(r: Rule, ctx: CheckContext):
    def finding(entity_type: EntityType, item, lang: str, text: str):
        fixed = text.lstrip()
        fixed = fixed[0].lower() + fixed[1:]
        return ctx.finding(
            r,
            entity_type,
            item.id,
            f"Meaning \"{text}\" starts with a capital letter.",
            field=f"meaning.{lang}",
            fix=Fix(f"Lower-case: \"{fixed}\"", entity_type, item.id, _with_meaning(item.data, lang, fixed)),
        )

    for item in ctx.state.kanji:
        for lang, text in item.data.get("meaning", {}).items():
            if _is_capitalized(text):
                yield finding(EntityType.kanji, item, lang, text)
    # Words count per kanji: all (or all but one) capitalised is a habit, a lone one is likely a name.
    for words in ctx.state.vocab_by_kanji.values():
        langs = {lang for item in words for lang in item.data.get("meaning", {})}
        for lang in sorted(langs):
            meant = [(item, item.data["meaning"][lang]) for item in words if item.data.get("meaning", {}).get(lang)]
            caps = [(item, text) for item, text in meant if _is_capitalized(text)]
            if len(caps) >= 2 and len(caps) >= len(meant) - 1:
                for item, text in caps:
                    yield finding(EntityType.vocab, item, lang, text)


def _is_capitalized(text: str) -> bool:
    stripped = text.lstrip()
    return stripped[:1].isupper() and not stripped[:2].isupper()


@rule(
    "text.whitespace",
    title="Stray whitespace",
    description="Leading, trailing or doubled spaces. Invisible on screen, but they break duplicate detection "
    "and sorting.",
    severity=Severity.warning,
    category="Formatting",
)
def whitespace(r: Rule, ctx: CheckContext):
    for entity_type, item, lang, text in _meanings(ctx):
        clean = _SPACES.sub(" ", text.strip())
        if clean != text:
            yield ctx.finding(
                r,
                entity_type,
                item.id,
                f"Meaning \"{text}\" has extra spaces.",
                field=f"meaning.{lang}",
                fix=Fix("Trim spaces", entity_type, item.id, _with_meaning(item.data, lang, clean)),
            )
    for item in ctx.state.vocab:
        tango = item.data["tango"]
        clean = re.sub(r"\s+", "", tango)
        if clean != tango:
            fixed = {**item.data, "tango": clean}
            yield ctx.finding(
                r,
                EntityType.vocab,
                item.id,
                f"Word \"{tango}\" contains spaces.",
                field="tango",
                fix=Fix("Remove spaces", EntityType.vocab, item.id, fixed),
            )


@rule(
    "text.meaning_missing",
    title="Missing meaning",
    description="Every kanji and word needs a meaning in the primary language; words without one cannot become "
    "cards, kanji without one are left out of generated material.",
    severity=Severity.error,
    category="Completeness",
)
def meaning_missing(r: Rule, ctx: CheckContext):
    for item in ctx.state.kanji:
        if not item.data.get("meaning", {}).get(ctx.language, "").strip() and not item.data.get("significance"):
            yield ctx.finding(
                r,
                EntityType.kanji,
                item.id,
                f"Kanji {item.data['char']} has no meaning in '{ctx.language}' and will be left out of exports.",
                field=f"meaning.{ctx.language}",
                severity=Severity.warning,
            )
    for item in ctx.state.vocab:
        if not item.data.get("meaning", {}).get(ctx.language, "").strip():
            yield ctx.finding(
                r, EntityType.vocab, item.id, f"Word has no meaning in '{ctx.language}'.", field=f"meaning.{ctx.language}"
            )
