"""Data-quality checks.

A rule is a function over the whole :class:`ContentState` that yields
:class:`Finding` objects. Rules never touch the database, so the same code runs
on the live data (health dashboard), on head + a proposal (review), and on an
import preview.

Findings may carry a :class:`Fix`: a complete replacement document, or ``None``
to delete the entity. Applying a fix is just another proposed change, so
autofixes go through review like everything else.
"""

from __future__ import annotations

import enum
import hashlib
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from kanjibase.domain.documents import EntityType, entity_key
from kanjibase.domain.state import ContentState
from kanjibase.external.reference import ReferenceData


class Severity(str, enum.Enum):
    error = "error"
    warning = "warning"
    info = "info"


SEVERITY_ORDER = {Severity.error: 0, Severity.warning: 1, Severity.info: 2}


@dataclass(frozen=True)
class Fix:
    label: str
    entity_type: EntityType
    entity_id: str
    #: The document after the fix; ``None`` deletes the entity.
    data: dict[str, Any] | None
    #: ``False`` for a judgement call (one of several readings, undoing something
    #: that may be intended). Those are offered, but never applied in bulk.
    safe: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "entity_type": self.entity_type.value,
            "entity_id": self.entity_id,
            "data": self.data,
            "safe": self.safe,
        }


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: Severity
    entity_type: EntityType
    entity_id: str
    key: str
    message: str
    field: str | None = None
    fix: Fix | None = None
    #: Other entities involved (the other half of a duplicate, ...).
    related: tuple[str, ...] = ()

    @property
    def fingerprint(self) -> str:
        """Identity across runs: the same problem on the same entity."""
        raw = "|".join([self.rule, self.entity_id, self.field or "", self.message])
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.fingerprint,
            "rule": self.rule,
            "severity": self.severity.value,
            "entity_type": self.entity_type.value,
            "entity_id": self.entity_id,
            "key": self.key,
            "field": self.field,
            "message": self.message,
            "fix": self.fix.as_dict() if self.fix else None,
            "related": list(self.related),
        }


@dataclass
class CheckContext:
    state: ContentState
    reference: ReferenceData
    language: str = "cs"

    def has_assets(self, entity_id: str) -> bool:
        return any(link["entity_id"] == entity_id for a in self.state.assets for link in a.data.get("links", []))

    def finding(
        self,
        rule: Rule,
        entity_type: EntityType,
        entity_id: str,
        message: str,
        *,
        data: dict[str, Any] | None = None,
        field: str | None = None,
        fix: Fix | None = None,
        severity: Severity | None = None,
        related: Iterable[str] = (),
    ) -> Finding:
        if data is None:
            item = self.state.get(entity_id)
            data = item.data if item else {}
        return Finding(
            rule=rule.code,
            severity=severity or rule.severity,
            entity_type=entity_type,
            entity_id=entity_id,
            key=entity_key(entity_type, data) if data else entity_id,
            message=message,
            field=field,
            fix=fix,
            related=tuple(related),
        )


#: Fields that say nothing about the content of an entry.
_BOOKKEEPING = {"position", "anki_guid"}


def covered_by(copy: dict[str, Any], keep: dict[str, Any], *, same_text: Callable[[str, str], bool]) -> bool:
    """Would deleting ``copy`` lose nothing that ``keep`` does not have?

    Meanings are compared with ``same_text``; every language ``copy`` fills in
    must be there in ``keep``. Everything else has to match exactly.
    """
    for name in (copy.keys() | keep.keys()) - _BOOKKEEPING - {"meaning", "tango"}:
        if copy.get(name) != keep.get(name):
            return False
    theirs = keep.get("meaning", {})
    return all(not text.strip() or same_text(text, theirs.get(lang, "")) for lang, text in copy.get("meaning", {}).items())


RuleFn = Callable[["Rule", CheckContext], Iterable[Finding]]


@dataclass(frozen=True)
class Rule:
    code: str
    title: str
    description: str
    severity: Severity
    category: str
    fn: RuleFn = field(repr=False, compare=False)
    #: Needs bundled dictionary data; skipped (and reported as such) without it.
    needs_reference: bool = False

    def run(self, ctx: CheckContext) -> list[Finding]:
        return list(self.fn(self, ctx))

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "title": self.title,
            "description": self.description,
            "severity": self.severity.value,
            "category": self.category,
            "needs_reference": self.needs_reference,
        }


RULES: dict[str, Rule] = {}


def rule(
    code: str,
    *,
    title: str,
    description: str,
    severity: Severity,
    category: str,
    needs_reference: bool = False,
) -> Callable[[RuleFn], RuleFn]:
    def register(fn: RuleFn) -> RuleFn:
        RULES[code] = Rule(code, title, description, severity, category, fn, needs_reference)
        return fn

    return register


@dataclass
class Report:
    findings: list[Finding]
    skipped_rules: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, int]:
        counts = Counter(f.severity.value for f in self.findings)
        return {s.value: counts.get(s.value, 0) for s in Severity}

    def by_rule(self) -> dict[str, int]:
        return dict(Counter(f.rule for f in self.findings))

    def for_entities(self, ids: set[str]) -> list[Finding]:
        return [f for f in self.findings if f.entity_id in ids or ids.intersection(f.related)]


def _load_rules() -> None:
    # Importing the modules registers their rules.
    from kanjibase.checks.rules import assets, collections, kanji, tags, text, vocab  # noqa: F401


def all_rules() -> list[Rule]:
    _load_rules()
    return list(RULES.values())


def run_checks(
    state: ContentState,
    reference: ReferenceData,
    *,
    language: str = "cs",
    rules: Iterable[str] | None = None,
) -> Report:
    _load_rules()
    ctx = CheckContext(state, reference, language)
    selected = [RULES[c] for c in rules] if rules is not None else list(RULES.values())
    findings: list[Finding] = []
    skipped: list[str] = []
    for r in selected:
        if r.needs_reference and not (reference.has_kanjidic or reference.has_words):
            skipped.append(r.code)
            continue
        findings.extend(r.run(ctx))
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], f.key, f.rule))
    return Report(findings, skipped)


@dataclass
class Delta:
    """What a proposal does to data quality."""

    introduced: list[Finding]
    resolved: list[Finding]
    #: Pre-existing findings on entities the proposal touches.
    remaining: list[Finding]

    def summary(self) -> dict[str, dict[str, int]]:
        def count(items: list[Finding]) -> dict[str, int]:
            c = Counter(f.severity.value for f in items)
            return {s.value: c.get(s.value, 0) for s in Severity}

        return {
            "introduced": count(self.introduced),
            "resolved": count(self.resolved),
            "remaining": count(self.remaining),
        }


def compare(before: Report, after: Report, touched: set[str]) -> Delta:
    before_ids = {f.fingerprint: f for f in before.findings}
    after_ids = {f.fingerprint: f for f in after.findings}
    introduced = [f for k, f in after_ids.items() if k not in before_ids]
    resolved = [f for k, f in before_ids.items() if k not in after_ids]
    remaining = [
        f for k, f in after_ids.items() if k in before_ids and (f.entity_id in touched or touched.intersection(f.related))
    ]
    return Delta(introduced, resolved, remaining)
