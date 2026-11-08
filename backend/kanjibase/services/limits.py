"""Safety nets: how much one guest or contributor may ask of the server.

Proposal limits are counted in the database. Builds are counted here, in
memory: a cached pack shares one job between everyone who asks for it, so the
job table cannot tell who caused how many builds. The budget lives as long as
the process — enough for the single web process KanjiBase runs as.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from kanjibase.core.config import Settings
from kanjibase.core.errors import RateLimited
from kanjibase.core.security import fingerprint
from kanjibase.generators.material import Format

#: Points one build takes from the hourly budget, by how heavy it is to make.
BUILD_COST = {
    Format.pdf: 10,
    Format.anki: 3,
    Format.html: 2,
    Format.json: 1,
    Format.lively: 1,
}

WINDOW_SECONDS = 60 * 60


def tier_limit(author, anonymous: int, contributor: int) -> int | None:
    """The limit that applies to ``author``; ``None`` when there is none."""
    if author.is_reviewer:
        return None
    limit = contributor if author.user is not None else anonymous
    return limit or None


def identity_keys(author, settings: Settings) -> list[str]:
    """Who to count against: the account, or a guest's browser and address
    (both, so rotating browser tokens does not reset the count)."""
    if author.user is not None:
        return [f"user:{author.user.id}"]
    keys = []
    for kind, value in (("client", author.client_token), ("ip", author.ip)):
        if value:
            keys.append(fingerprint(f"{kind}:{value}", secret=settings.secret_key))
    return keys


def pack_kanji_limit(author, settings: Settings, fmt: Format) -> int | None:
    """Most kanji ``author`` may put in one pack of ``fmt``."""
    if author.user is not None:
        return None
    limit = settings.anonymous_pdf_kanji if fmt is Format.pdf else settings.anonymous_pack_kanji
    return limit or None


class BuildBudget:
    """Build points spent per identity over the last hour."""

    def __init__(self) -> None:
        self._spent: dict[str, deque[tuple[float, int]]] = defaultdict(deque)
        self._lock = Lock()

    def _used(self, key: str, now: float) -> int:
        spent = self._spent[key]
        while spent and spent[0][0] <= now - WINDOW_SECONDS:
            spent.popleft()
        if not spent:
            del self._spent[key]
            return 0
        return sum(points for _, points in spent)

    def charge(self, keys: list[str], points: int, limit: int | None) -> None:
        """Take ``points`` from every key's budget, or raise when one has too few."""
        if limit is None or not keys:
            return
        with self._lock:
            now = time.monotonic()
            if any(self._used(key, now) + points > limit for key in keys):
                raise RateLimited("You have built a lot of packs in the last hour — please try again later.")
            for key in keys:
                self._spent[key].append((now, points))
