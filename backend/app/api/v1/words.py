"""Looking a word up before adding it. Adding itself goes through ``POST /sync``."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import CurrentUserDep, WordServiceDep
from app.models.word import WordLookup
from app.services.library_sync import LibrarySyncError

router = APIRouter(prefix="/words", tags=["words"])


@router.get("/lookup", response_model=WordLookup)
async def look_up(
    _: CurrentUserDep, words: WordServiceDep, q: Annotated[str, Query(min_length=1, max_length=64)]
) -> WordLookup:
    """KanjiBase's words for a text, whether or not a course teaches them, and
    how a dictionary reads it."""
    query = q.strip()
    if not query:
        return WordLookup(words=[], readings=[])
    try:
        return await words.lookup(query)
    except LibrarySyncError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="KanjiBase cannot be reached right now."
        ) from exc
