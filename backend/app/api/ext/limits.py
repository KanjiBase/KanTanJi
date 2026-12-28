"""How often one caller may call the external API.

Counted in this process's memory: the server runs as one process (README,
"Limitations"). Several workers would each count on their own.
"""

from __future__ import annotations

import time
from collections import deque

WINDOW_SECONDS = 60.0


class RateLimiter:
    def __init__(self) -> None:
        self._calls: dict[str, deque[float]] = {}

    def allow(self, key: str, per_minute: int, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        calls = self._calls.setdefault(key, deque())
        while calls and calls[0] <= now - WINDOW_SECONDS:
            calls.popleft()
        if len(calls) >= per_minute:
            return False
        calls.append(now)
        return True

    def clear(self) -> None:
        self._calls.clear()


limiter = RateLimiter()
