from __future__ import annotations

import pytest

from rafael.core.errors import RateLimitedError
from rafael.security.ratelimit import RateLimiter


class FakeMonotonic:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def test_burst_then_blocked_then_refilled() -> None:
    clock = FakeMonotonic()
    limiter = RateLimiter(capacity=3, refill_per_second=1.0, clock=clock)
    for _ in range(3):
        limiter.check("sess_a")
    with pytest.raises(RateLimitedError):
        limiter.check("sess_a")
    clock.t += 1.0
    limiter.check("sess_a")


def test_keys_are_independent() -> None:
    limiter = RateLimiter(capacity=1, refill_per_second=0.001, clock=FakeMonotonic())
    limiter.check("sess_a")
    limiter.check("sess_b")
    with pytest.raises(RateLimitedError):
        limiter.check("sess_a")


def test_memory_is_bounded() -> None:
    limiter = RateLimiter(capacity=1, refill_per_second=1, clock=FakeMonotonic(), max_keys=10)
    for i in range(100):
        limiter.check(f"ip_{i}")
    assert len(limiter._buckets) == 10
