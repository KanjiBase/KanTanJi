"""Running the checks against live data, proposals and unsaved edits."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from kanjibase.checks.engine import Delta, Finding, Report, compare, run_checks
from kanjibase.db.models import Suppression, User
from kanjibase.domain.documents import word_home
from kanjibase.domain.state import ContentState, Overlay
from kanjibase.external.reference import ReferenceData
from kanjibase.repositories import ContentRepository, SuppressionRepository

#: Report for the head state, keyed by revision. Head reports are the expensive
#: part of every proposal view and only change when something is merged.
_HEAD_CACHE: dict[tuple[int, str, int], Report] = {}


class CheckService:
    def __init__(
        self,
        content: ContentRepository,
        suppressions: SuppressionRepository,
        reference: ReferenceData,
        *,
        language: str,
    ) -> None:
        self.content = content
        self.suppressions = suppressions
        self.reference = reference
        self.language = language

    def run(self, state: ContentState) -> Report:
        return run_checks(state, self.reference, language=self.language)

    async def head(self) -> tuple[ContentState, Report]:
        state = await self.content.load_state()
        head = await self.content.head_revision()
        # created_at disambiguates databases that reuse revision numbers (tests).
        key = (head.id if head else 0, str(head.created_at) if head else "", id(self.reference))
        report = _HEAD_CACHE.get(key)
        if report is None:
            _HEAD_CACHE.clear()
            report = _HEAD_CACHE[key] = self.run(state)
        return state, report

    async def suppressed_ids(self) -> set[str]:
        return {s.finding_id for s in await self.suppressions.all()}

    async def health(self) -> dict[str, Any]:
        state, report = await self.head()
        suppressed = await self.suppressed_ids()
        findings = [f for f in report.findings if f.fingerprint not in suppressed]
        visible = Report(findings, report.skipped_rules)
        return {
            "summary": visible.summary(),
            "by_rule": visible.by_rule(),
            "suppressed": len(report.findings) - len(findings),
            "skipped_rules": report.skipped_rules,
            "findings": [{**f.as_dict(), "kanji": _kanji_of(state, f)} for f in findings],
        }

    async def delta(self, overlay: Iterable[Overlay]) -> tuple[Delta, ContentState]:
        overlay = list(overlay)
        state, before = await self.head()
        after_state = state.with_changes(overlay)
        after = self.run(after_state)
        delta = compare(before, after, {c.id for c in overlay})
        suppressed = await self.suppressed_ids()
        delta.introduced = [f for f in delta.introduced if f.fingerprint not in suppressed]
        delta.remaining = [f for f in delta.remaining if f.fingerprint not in suppressed]
        return delta, after_state

    async def safe_finding_ids(self, *, rule: str | None = None, severity: str | None = None) -> list[str]:
        """Findings a click on "fix automatically" covers, narrowed like the dashboard."""
        _, report = await self.head()
        suppressed = await self.suppressed_ids()
        return [
            f.fingerprint
            for f in report.findings
            if f.fix is not None
            and f.fix.safe
            and f.fingerprint not in suppressed
            and (rule is None or f.rule == rule)
            and (severity is None or f.severity.value == severity)
        ]

    async def compose_fixes(
        self, finding_ids: Iterable[str], *, safe_only: bool = False, skip_entities: Iterable[str] = (), max_passes: int = 25
    ) -> tuple[dict[str, Overlay], list[str]]:
        """Apply the fixes of the chosen findings, one per entry per pass.

        Fixes are whole documents computed against the head, so two fixes of
        one field (capitalisation and whitespace of the same meaning) cannot
        simply be merged. Instead the chosen rules are re-run on the partially
        fixed data until nothing they flagged remains fixable. Those later
        passes never go beyond what was asked for: findings marked as intended
        stay, and ``safe_only`` keeps judgement calls out.

        Returns the final document per entry and the fix labels applied.
        """
        state, report = await self.head()
        chosen = set(finding_ids)
        skip = set(skip_entities)
        suppressed = await self.suppressed_ids() - chosen
        wanted = {f.fingerprint: f for f in report.findings if f.fingerprint in chosen and f.entity_id not in skip}
        targets = {(f.rule, f.entity_id) for f in wanted.values() if f.fix is not None}
        rules = sorted({rule for rule, _ in targets})
        fixed: dict[str, Overlay] = {}
        labels: list[str] = []
        findings = [f for f in wanted.values() if f.fix is not None]
        for _ in range(max_passes):
            touched: set[str] = set()
            for finding in findings:
                fix = finding.fix
                if (
                    fix is None
                    or (finding.rule, finding.entity_id) not in targets
                    or fix.entity_id in touched
                    or finding.fingerprint in suppressed
                    or (safe_only and not fix.safe)
                ):
                    continue
                touched.add(fix.entity_id)
                fixed[fix.entity_id] = Overlay(fix.entity_id, fix.entity_type, fix.data)
                labels.append(fix.label)
            if not touched:
                break
            state = state.with_changes(fixed[i] for i in touched)
            findings = run_checks(state, self.reference, language=self.language, rules=rules).findings
        return fixed, labels

    async def suppress(self, finding: dict[str, Any], *, reason: str, user: User) -> None:
        await self.suppressions.remove(finding["id"])
        await self.suppressions.add(
            Suppression(
                finding_id=finding["id"],
                rule=finding["rule"],
                entity_id=finding["entity_id"],
                reason=reason,
                created_by_id=user.id,
            )
        )

    async def unsuppress(self, finding_id: str) -> None:
        await self.suppressions.remove(finding_id)


def _kanji_of(state: ContentState, finding: Finding) -> str | None:
    """The kanji page a finding shows up on (words belong to their kanji)."""
    item = state.get(finding.entity_id)
    if item is None:
        return None
    return item.data.get("char") or word_home(item.data)


def delta_out(delta: Delta) -> dict[str, Any]:
    def out(items: list[Finding]) -> list[dict[str, Any]]:
        return [f.as_dict() for f in items]

    return {
        "summary": delta.summary(),
        "introduced": out(delta.introduced),
        "resolved": out(delta.resolved),
        "remaining": out(delta.remaining),
    }
