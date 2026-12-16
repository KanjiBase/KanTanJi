"""Browsing content, its history and the reference dictionaries."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query

from kanjibase.api.deps import (
    AdminDep,
    ContentRepositoryDep,
    ContentServiceDep,
    ReferenceDep,
    SessionDep,
    SettingsDep,
)
from kanjibase.core.errors import Conflict, InvalidData, NotFound
from kanjibase.db.models import OPEN_STATUSES, Release
from kanjibase.domain import furigana
from kanjibase.domain.diff import diff
from kanjibase.domain.documents import CONTENT_TYPES, VOCAB_LABELS, EntityType, License
from kanjibase.external.reference import ATTRIBUTION
from kanjibase.repositories import ProposalRepository
from kanjibase.services.content import entity_out

router = APIRouter(tags=["content"])


@router.get("/stats")
async def stats(content: ContentRepositoryDep, session: SessionDep) -> dict[str, Any]:
    head = await content.head_revision()
    _, open_count = await ProposalRepository(session).list(statuses=OPEN_STATUSES, limit=1)
    return {
        "counts": await content.counts(),
        "open_proposals": open_count,
        "head_revision": head.id if head else None,
        "head_at": head.created_at.isoformat() if head else None,
    }


@router.get("/meta")
async def meta(reference: ReferenceDep, settings: SettingsDep) -> dict[str, Any]:
    """Vocabulary for forms: labels, licences, entity types, content languages, data attribution."""
    return {
        "labels": list(VOCAB_LABELS),
        "licenses": [license.value for license in License],
        "entity_types": [t.value for t in CONTENT_TYPES],
        "languages": list(dict.fromkeys([settings.primary_language, *settings.languages])),
        "primary_language": settings.primary_language,
        "attribution": ATTRIBUTION,
        "reference": {"kanjidic": reference.has_kanjidic, "words": reference.has_words},
    }


@router.get("/entities")
async def list_entities(
    content: ContentRepositoryDep,
    session: SessionDep,
    type: EntityType = EntityType.kanji,
    q: str | None = None,
    keys: Annotated[list[str] | None, Query()] = None,
    ids: Annotated[
        list[str] | None,
        Query(description="Exact entity ids, of any type; other filters are ignored. Unknown ids are skipped."),
    ] = None,
    tag: Annotated[str | None, Query(description="A whole tag (genki:L04) or a namespace (genki).")] = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> dict[str, Any]:
    if ids:
        wanted = list(dict.fromkeys(ids))[:1000]
        found = await content.get_many(wanted)
        pending = {c.entity_id: c.proposal_id for c in await ProposalRepository(session).open_for_entities(found)}
        items = [{**entity_out(found[i]), "proposal": pending.get(i)} for i in wanted if i in found]
        return {"total": len(items), "items": items}
    if type not in CONTENT_TYPES:
        raise InvalidData("Translations are listed per entry: see /translations.")
    rows, total = await content.search(type, query=q, keys=keys, tag=tag, offset=offset, limit=limit)
    return {"total": total, "items": [entity_out(r) for r in rows]}


@router.get("/entities/{entity_id}")
async def get_entity(entity_id: str, service: ContentServiceDep) -> dict[str, Any]:
    return entity_out(await service.get_entity(entity_id))


@router.get("/entities/{entity_id}/history")
async def entity_history(entity_id: str, content: ContentRepositoryDep) -> list[dict[str, Any]]:
    rows = await content.history_of(entity_id)
    if not rows:
        raise NotFound("No history for this entry.")
    out = []
    for index, (version, revision) in enumerate(rows):
        previous = rows[index + 1][0].data if index + 1 < len(rows) else None
        out.append(
            {
                "revision_id": revision.id,
                "message": revision.message,
                "proposal_id": revision.proposal_id,
                "proposer": revision.proposer,
                "merged_by": revision.author.username if revision.author else None,
                "created_at": revision.created_at.isoformat(),
                "op": version.op.value,
                "data": version.data,
                "diff": [d.as_dict() for d in diff(previous, version.data)],
            }
        )
    return out


@router.get("/kanji/{char}")
async def kanji_detail(char: str, service: ContentServiceDep, session: SessionDep) -> dict[str, Any]:
    detail = await service.kanji_detail(char)
    ids = [detail["kanji"]["id"], *(w["id"] for w in detail["vocab"])]
    pending = await ProposalRepository(session).open_for_entities(ids)
    detail["open_proposals"] = sorted({c.proposal_id for c in pending})
    return detail


@router.get("/kana")
async def kana_words(content: ContentRepositoryDep) -> list[dict[str, Any]]:
    """Every word written without kanji, anchored or not."""
    state = await content.load_state()
    return [{"id": item.id, "data": item.data} for item in state.kana_words]


@router.get("/revisions")
async def revisions(
    content: ContentRepositoryDep, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)
) -> list[dict[str, Any]]:
    return [
        {
            "id": r.id,
            "message": r.message,
            "proposal_id": r.proposal_id,
            "proposer": r.proposer,
            "merged_by": r.author.username if r.author else None,
            "change_count": r.change_count,
            "created_at": r.created_at.isoformat(),
        }
        for r in await content.revisions(offset=offset, limit=limit)
    ]


@router.get("/revisions/{revision_id}")
async def revision_detail(revision_id: int, content: ContentRepositoryDep) -> dict[str, Any]:
    revision = await content.get_revision(revision_id)
    if revision is None:
        raise NotFound("Revision not found.")
    changes = [
        {
            "entity_id": change.entity_id,
            "entity_type": change.entity_type,
            "key": change.key,
            "op": change.op.value,
            "diff": [d.as_dict() for d in diff(change.before, change.after)],
        }
        for change in await content.revision_changes(revision_id)
    ]
    return {
        "id": revision.id,
        "message": revision.message,
        "proposal_id": revision.proposal_id,
        "proposer": revision.proposer,
        "merged_by": revision.author.username if revision.author else None,
        "created_at": revision.created_at.isoformat(),
        "changes": changes,
    }


@router.get("/releases")
async def releases(content: ContentRepositoryDep) -> list[dict[str, Any]]:
    return [
        {"tag": r.tag, "revision_id": r.revision_id, "notes": r.notes, "created_at": r.created_at.isoformat()}
        for r in await content.releases()
    ]


@router.post("/releases", status_code=201)
async def create_release(body: dict[str, str], admin: AdminDep, content: ContentRepositoryDep) -> dict[str, Any]:
    tag = (body.get("tag") or "").strip()
    if not tag:
        raise InvalidData("A release needs a tag, e.g. 2026.10.")
    if await content.release_by_tag(tag):
        raise Conflict(f"Release {tag} exists.")
    head = await content.head_revision()
    if head is None:
        raise InvalidData("There is no data to release yet.")
    release = await content.add_release(
        Release(tag=tag, revision_id=head.id, notes=body.get("notes", ""), created_by_id=admin.id)
    )
    return {"tag": release.tag, "revision_id": release.revision_id}


# -- reference dictionaries -------------------------------------------------
@router.get("/reference/kanji/{char}")
async def reference_kanji(char: str, service: ContentServiceDep) -> dict[str, Any]:
    return service.reference_for(char)


@router.get("/reference/word")
async def reference_word(surface: str, reference: ReferenceDep) -> dict[str, Any]:
    """Dictionary readings for a written form — used to auto-fill furigana while typing."""
    surface = furigana.strip(surface)
    readings = reference.readings_of(surface)
    return {
        "surface": surface,
        "readings": [
            {"reading": r, "furigana": markup, "irregular": furigana.parse(markup).has_group}
            for r, markup in readings.items()
        ],
    }


@router.get("/reference/radicals")
async def radicals(reference: ReferenceDep) -> list[dict[str, Any]]:
    return [{"number": n, **r} for n, r in sorted(reference.radicals.items())]


@router.post("/furigana/parse")
async def parse_furigana(body: dict[str, str]) -> dict[str, Any]:
    parsed = furigana.parse(body.get("text", ""))
    return {
        "surface": parsed.surface,
        "reading": parsed.reading,
        "segments": [{"base": s.base, "ruby": s.ruby, "group": s.group} for s in parsed.segments],
        "errors": parsed.errors,
        "html": furigana.to_html(body.get("text", "")),
    }
