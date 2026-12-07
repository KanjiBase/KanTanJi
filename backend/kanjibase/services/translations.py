"""Moving entries written before translations existed to the split storage.

Such an entry still holds its text in its own document (see
:func:`kanjibase.domain.translations.is_combined`). It reads the same either
way, and any merged edit splits it; :func:`plan_split` and :func:`apply_split`
do the rest at once, as one recorded revision that changes no content.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from kanjibase.db.models import ChangeOp, Revision
from kanjibase.domain.diff import diff
from kanjibase.domain.documents import EntityType, validate_document
from kanjibase.domain.translations import join, split
from kanjibase.repositories import Head
from kanjibase.services.content import ContentService, PlannedChange

MESSAGE = "Store entry texts as translations"


@dataclass(frozen=True)
class SplitProblem:
    entity_id: str
    entity_type: str
    key: str
    #: Fields whose text would read differently after the split.
    fields: list[str]


@dataclass
class SplitPlan:
    ready: list[Head] = field(default_factory=list)
    problems: list[SplitProblem] = field(default_factory=list)
    #: (type, language) -> translations the split creates.
    translations: dict[tuple[str, str], int] = field(default_factory=dict)

    def summary(self) -> str:
        lines = [f"Entries to split: {len(self.ready)}", f"Entries that would change, left alone: {len(self.problems)}"]
        for (entity_type, lang), count in sorted(self.translations.items()):
            lines.append(f"  {entity_type} translations into {lang}: {count}")
        for problem in self.problems:
            lines.append(f"  ! {problem.entity_type} {problem.key} ({problem.entity_id}): {', '.join(problem.fields)}")
        return "\n".join(lines)


def _round_trip(head: Head, primary: str, languages: list[str]) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    entity_type = EntityType(head.type)
    document = validate_document(entity_type, head.data)
    base, translations = split(entity_type, document, head.id, {}, primary)
    stored = {lang: doc for lang, doc in translations.items() if doc is not None}
    joined = join(entity_type, base, stored, primary, languages)
    return document, stored, [change.field for change in diff(document, joined)]


def plan_split(entries: list[Head], primary: str, languages: list[str]) -> SplitPlan:
    """Which combined entries split without changing what they read as.

    One that would change — in practice one that is no longer a valid document —
    is reported, not split: fix it through a proposal, then run again.
    """
    plan = SplitPlan()
    for head in entries:
        try:
            _, stored, changed = _round_trip(head, primary, languages)
        except ValidationError as exc:
            changed = [".".join(str(part) for part in error["loc"]) or "document" for error in exc.errors()]
            stored = {}
        if changed:
            plan.problems.append(SplitProblem(head.id, head.type, head.key, changed))
            continue
        plan.ready.append(head)
        for lang in stored:
            plan.translations[(head.type, lang)] = plan.translations.get((head.type, lang), 0) + 1
    return plan


async def apply_split(plan: SplitPlan, service: ContentService) -> Revision | None:
    if not plan.ready:
        return None
    return await service.commit(
        [PlannedChange(h.id, EntityType(h.type), ChangeOp.update, h.data) for h in plan.ready],
        message=MESSAGE,
        author=None,
        proposer="split-translations",
    )

