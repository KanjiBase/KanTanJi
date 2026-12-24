"""Looking a word up before adding it, and linking one to KanjiBase later.
Adding itself goes through ``POST /sync``."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.api.deps import CurrentUserDep, WordServiceDep
from app.models.word import KanjiBaseChoice, WordLookup, WordPairings
from app.services.library_sync import LibrarySyncError
from app.services.word_service import WordError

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
        raise _unreachable() from exc


class PairRequest(BaseModel):
    #: ``None``: leave the word as it is, and stop asking.
    kb_entity_id: str | None = Field(default=None, max_length=36)
    kb_choice: KanjiBaseChoice = "replace"


@router.get("/pairings", response_model=WordPairings)
async def pairings(user: CurrentUserDep, words: WordServiceDep) -> WordPairings:
    """The learner's words KanjiBase lacked, and what became of them there."""
    return await words.pairings(user)


@router.post("/{word_id}/pair", status_code=status.HTTP_204_NO_CONTENT)
async def pair(word_id: uuid.UUID, payload: PairRequest, user: CurrentUserDep, words: WordServiceDep) -> None:
    """Link a word of an own imported deck to KanjiBase's, taking its text or keeping one's own."""
    try:
        await words.pair(user, word_id, payload.kb_entity_id, payload.kb_choice)
    except WordError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LibrarySyncError as exc:
        raise _unreachable() from exc


def _unreachable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="KanjiBase cannot be reached right now."
    )
