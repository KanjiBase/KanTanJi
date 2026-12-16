"""Entry texts per language: moving older entries to split storage, and finding gaps.

Such an entry still holds its text in its own document (see
:func:`kanjibase.domain.translations.is_combined`). It reads the same either
way, and any merged edit splits it; :func:`plan_split` and :func:`apply_split`
do the rest at once, as one recorded revision that changes no content.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from kanjibase.core.errors import InvalidData, NotFound
from kanjibase.db.models import ChangeOp, Revision
from kanjibase.domain.diff import diff
from kanjibase.domain.documents import CONTENT_TYPES, EntityType, validate_document
from kanjibase.domain.translations import LanguageGaps, gaps, join, split, translation_id, unknown_languages
from kanjibase.repositories import ContentRepository, Head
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

    One that would change — in practice one that is no longer a valid document,
    or one with text in a language that is not configured — is reported, not
    split: fix it through a proposal (or configure the language), then run again.
    """
    plan = SplitPlan()
    for head in entries:
        unknown = unknown_languages(EntityType(head.type), head.data, languages)
        if unknown:
            plan.problems.append(SplitProblem(head.id, head.type, head.key, [f"meaning.{lang}" for lang in unknown]))
            continue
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



# -- gaps and coverage ------------------------------------------------------------
_TYPE_ORDER = {t: n for n, t in enumerate(CONTENT_TYPES)}
#: ``status`` filters of :meth:`TranslationGapService.gaps`.
GAP_STATUSES = ("incomplete", "missing", "outdated", "orphans", "all")


@dataclass
class EntryText:
    """One entry with its text in every configured language."""

    head: Head
    #: The entry's language-free document.
    base: dict[str, Any]
    translations: dict[str, dict[str, Any]]
    gaps: dict[str, LanguageGaps]


class TranslationGapService:
    """Where translations are missing, outdated or left over, and how complete each language is."""

    def __init__(self, content: ContentRepository) -> None:
        self.content = content

    @property
    def languages(self) -> list[str]:
        return self.content.languages

    def check_language(self, lang: str) -> None:
        if lang not in self.languages:
            raise InvalidData(f"{lang} is not a language of this database (it has {', '.join(self.languages)}).")

    def _entry(self, head: Head, base: dict[str, Any], translations: dict[str, dict[str, Any]]) -> EntryText:
        return EntryText(head, base, translations, gaps(head.type, base, translations, self.languages))

    async def entries(self, *, collection_id: str | None = None, entity_type: EntityType | None = None) -> list[EntryText]:
        if entity_type is not None and entity_type not in CONTENT_TYPES:
            raise InvalidData("Translations have no translations of their own.")
        types = [entity_type] if entity_type else list(CONTENT_TYPES)
        if collection_id is not None:
            collection = (await self.content.entry_parts([collection_id])).get(collection_id)
            if collection is None or collection[0].type != EntityType.collection.value:
                raise NotFound("Collection not found.")
            chars = {char for lesson in collection[1].get("lessons") or [] for char in lesson.get("kanji") or []}
        parts = await self.content.all_entry_parts(types)
        out = []
        for head, base, translations in parts:
            if collection_id is not None and not (
                head.id == collection_id
                or (head.type == EntityType.kanji.value and head.key in chars)
                or (head.type == EntityType.vocab.value and head.parent in chars)
            ):
                continue
            out.append(self._entry(head, base, translations))
        out.sort(key=lambda e: (_TYPE_ORDER[EntityType(e.head.type)], e.head.created_revision_id, e.head.key))
        return out

    async def entry(self, entity_id: str) -> EntryText:
        found = (await self.content.entry_parts([entity_id])).get(entity_id)
        if found is None:
            raise NotFound("Entry not found.")
        return self._entry(*found)

    async def coverage(self, *, collection_id: str | None = None) -> dict[str, Any]:
        entries = await self.entries(collection_id=collection_id)
        by_type: dict[str, dict[str, Any]] = {}
        for entry in entries:
            counts = by_type.setdefault(
                entry.head.type,
                {"total": 0, "languages": {lang: _zero() for lang in self.languages}},
            )
            counts["total"] += 1
            for lang, gap in entry.gaps.items():
                _count(counts["languages"][lang], gap)
        # Kanji and words are what a learner studies: the headline number.
        studied = [e for e in entries if e.head.type in (EntityType.kanji.value, EntityType.vocab.value)]
        overall = {lang: _zero() for lang in self.languages}
        for entry in studied:
            for lang, gap in entry.gaps.items():
                _count(overall[lang], gap)
        return {
            "languages": self.languages,
            "primary_language": self.content.primary,
            "collection_id": collection_id,
            "total": len(studied),
            "overall": {
                lang: {**c, "percent": round(100 * c["exists"] / len(studied), 1) if studied else 0.0}
                for lang, c in overall.items()
            },
            "types": by_type,
        }

    async def gaps(
        self,
        lang: str,
        *,
        status: str = "incomplete",
        collection_id: str | None = None,
        entity_type: EntityType | None = None,
        query: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[EntryText], int]:
        self.check_language(lang)
        if status not in GAP_STATUSES:
            raise InvalidData(f"Unknown status {status!r}; use one of {', '.join(GAP_STATUSES)}.")
        matching = [
            e
            for e in await self.entries(collection_id=collection_id, entity_type=entity_type)
            if _has_status(e.gaps[lang], status) and (not query or query in e.head.key)
        ]
        return matching[offset : offset + limit], len(matching)


def _zero() -> dict[str, int]:
    return {"exists": 0, "complete": 0, "missing": 0, "outdated": 0, "orphans": 0}


def _count(counts: dict[str, int], gap: LanguageGaps) -> None:
    counts["exists"] += gap.exists
    counts["complete"] += gap.complete
    counts["missing"] += bool(not gap.exists or gap.missing)
    counts["outdated"] += gap.outdated
    counts["orphans"] += bool(gap.orphans)


def _has_status(gap: LanguageGaps, status: str) -> bool:
    match status:
        case "missing":
            return not gap.exists or bool(gap.missing)
        case "outdated":
            return gap.outdated
        case "orphans":
            return bool(gap.orphans)
        case "incomplete":
            return not gap.complete or bool(gap.orphans)
    return True


def entry_text_out(entry: EntryText) -> dict[str, Any]:
    return {
        "id": entry.head.id,
        "type": entry.head.type,
        "key": entry.head.key,
        "revision_id": entry.head.revision_id,
        "entry": entry.base,
        "translations": {
            lang: {
                "id": translation_id(entry.head.id, lang),
                "data": entry.translations.get(lang),
                "exists": gap.exists,
                "missing": gap.missing,
                "outdated": gap.outdated,
                "orphans": gap.orphans,
                "complete": gap.complete,
            }
            for lang, gap in entry.gaps.items()
        },
    }
