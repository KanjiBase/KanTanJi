"""The external API's rate limiter: counts per key, and its memory stays bounded."""

from __future__ import annotations

from app.api.ext.limits import WINDOW_SECONDS, RateLimiter


def test_a_key_is_refused_past_its_limit_until_the_window_moves_on():
    limiter = RateLimiter()
    assert [limiter.allow("a", 2, now=0.0) for _ in range(3)] == [True, True, False]
    assert limiter.allow("a", 2, now=WINDOW_SECONDS + 0.1)


def test_keys_whose_window_is_empty_are_forgotten():
    limiter = RateLimiter()
    for n in range(100):
        limiter.allow(f"spoofed-{n}", 10, now=float(n) / 100)
    assert len(limiter) == 100
    limiter.allow("later", 10, now=WINDOW_SECONDS + 1)
    assert len(limiter) == 1


def test_a_refused_call_does_not_keep_a_key():
    limiter = RateLimiter()
    assert not limiter.allow("none-allowed", 0, now=0.0)
    assert len(limiter) == 0


def test_the_number_of_keys_is_capped_and_the_oldest_go_first():
    limiter = RateLimiter(max_keys=3)
    for n, key in enumerate(["a", "b", "c"]):
        limiter.allow(key, 1, now=float(n))
    assert not limiter.allow("a", 1, now=3.0)
    assert limiter.allow("d", 1, now=4.0)
    assert len(limiter) == 3
    # "a" was the least recently counted, so it went and starts afresh; "c" still counts.
    assert limiter.allow("a", 1, now=5.0)
    assert not limiter.allow("c", 1, now=6.0)
