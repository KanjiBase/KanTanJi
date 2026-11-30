"""Administration: where the shared library comes from, and syncing it now."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import AdminDep, SessionDep, SettingsDep
from app.db import models
from app.services import library_sync
from app.services.library_sync import LibrarySync

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/library")
async def library_status(_: AdminDep, settings: SettingsDep, session: SessionDep) -> dict[str, Any]:
    """Which library decks exist, the KanjiBase revision (and release, if it
    is one) each was synced from, and what the last sync in this process did."""
    decks = await session.scalars(
        select(models.Deck).where(models.Deck.kind == models.DeckKind.library).order_by(models.Deck.title)
    )
    return {
        "kanjibase_url": settings.kanjibase_url,
        "sync_enabled": settings.library_sync_enabled,
        "follow": settings.kanjibase_follow,
        "decks": [
            {
                "id": deck.slug or str(deck.id),
                "title": deck.title,
                "release": deck.kb_release,
                "revision_id": deck.kb_revision_id,
                "archived": deck.archived_at is not None,
            }
            for deck in decks
        ],
        "last_sync": asdict(library_sync.LAST_SUMMARY) if library_sync.LAST_SUMMARY else None,
    }


@router.post("/library/sync")
async def sync_library(_: AdminDep, settings: SettingsDep, force: bool = False) -> dict[str, Any]:
    """Sync from KanjiBase now, instead of waiting for the next poll."""
    summary = await LibrarySync(settings).run(force=force)
    if summary.error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=summary.error)
    return asdict(summary)
