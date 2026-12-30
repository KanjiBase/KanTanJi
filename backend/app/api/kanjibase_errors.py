"""What a caller is told when KanjiBase cannot be read."""

from __future__ import annotations

import logging

from fastapi import HTTPException, status

from app.services.library_sync import LibrarySyncError

logger = logging.getLogger(__name__)


def kanjibase_unreachable(exc: LibrarySyncError) -> HTTPException:
    """The reason names the server's own addresses, so it stays in the log."""
    logger.warning("KanjiBase could not be read: %s", exc)
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "KanjiBase cannot be reached right now.")
