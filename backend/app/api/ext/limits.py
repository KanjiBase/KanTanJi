"""How often one caller may call the external API.

Counted in this process's memory: the server runs as one process (README,
"Limitations"). Several workers would each count on their own.

Keys come partly from what callers send (their address), so the memory is
bounded: a key whose window is empty is forgotten, and past ``max_keys`` the
least recently counted key goes.
"""

from __future__ import annotations

import time
from collections import OrderedDict, deque

WINDOW_SECONDS = 60.0
MAX_KEYS = 100_000


class RateLimiter:
    def __init__(self, max_keys: int = MAX_KEYS) -> None:
        #: Ordered by each key's latest counted call, oldest first.
        self._calls: OrderedDict[str, deque[float]] = OrderedDict()
        self._max_keys = max_keys

    def __len__(self) -> int:
        return len(self._calls)

    def allow(self, key: str, per_minute: int, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        horizon = now - WINDOW_SECONDS
        self._forget_until(horizon)
        calls = self._calls.get(key)
        if calls is not None:
            while calls and calls[0] <= horizon:
                calls.popleft()
        if len(calls or ()) >= per_minute:
            return False
        if calls is None:
            if len(self._calls) >= self._max_keys:
                self._calls.popitem(last=False)
            calls = self._calls[key] = deque()
        calls.append(now)
        self._calls.move_to_end(key)
        return True

    def _forget_until(self, horizon: float) -> None:
        while self._calls:
            key, calls = next(iter(self._calls.items()))
            if calls[-1] > horizon:
                return
            del self._calls[key]

    def clear(self) -> None:
        self._calls.clear()


limiter = RateLimiter()
#: Unauthenticated callers, by address, apart from the token buckets: a flood of
#: addresses that fills this one must not push a token's count out of memory.
connect_limiter = RateLimiter()
