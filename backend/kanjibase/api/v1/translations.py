"""Entry texts per language: coverage, gaps to fill, one entry's translations.

Read-only and open to everyone, like the content itself: filling a gap is a
proposal (``entity_type: translation``) anyone may open.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from kanjibase.api.deps import ContentRepositoryDep
from kanjibase.domain.documents import EntityType
from kanjibase.services.translations import GAP_STATUSES, TranslationGapService, entry_text_out

router = APIRouter(prefix="/translations", tags=["translations"])


@router.get("/coverage")
async def coverage(content: ContentRepositoryDep, collection: str | None = None) -> dict[str, Any]:
    """How many entries exist, are complete or outdated in each language — of a collection, or of everything."""
    return await TranslationGapService(content).coverage(collection_id=collection)


@router.get("/gaps")
async def gaps(
    content: ContentRepositoryDep,
    lang: str,
    status: str = Query("incomplete", description=f"One of {', '.join(GAP_STATUSES)}."),
    collection: str | None = None,
    type: EntityType | None = None,
    q: str | None = None,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
) -> dict[str, Any]:
    """Entries whose ``lang`` text is missing, incomplete, outdated or has left-over parts, with every language's text."""
    entries, total = await TranslationGapService(content).gaps(
        lang, status=status, collection_id=collection, entity_type=type, query=q, offset=offset, limit=limit
    )
    return {"total": total, "items": [entry_text_out(e) for e in entries]}


@router.get("/entries/{entity_id}")
async def entry(entity_id: str, content: ContentRepositoryDep) -> dict[str, Any]:
    """One entry's text in every language, with what each lacks."""
    return entry_text_out(await TranslationGapService(content).entry(entity_id))
