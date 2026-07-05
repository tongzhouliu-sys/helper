"""Login rate limiter (DEVELOPMENT_PLAN.md E7-T04): allow up to the limit
within a window, then block."""

import fakeredis
import pytest
from api.auth.rate_limit import within_rate_limit


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


async def test_allows_up_to_limit_then_blocks(redis: fakeredis.FakeAsyncRedis) -> None:
    key = "login_rate:otp:wa-1"
    results = [await within_rate_limit(redis, key, limit=3, window_seconds=60) for _ in range(4)]
    assert results == [True, True, True, False]


async def test_separate_keys_have_independent_windows(redis: fakeredis.FakeAsyncRedis) -> None:
    assert await within_rate_limit(redis, "login_rate:otp:a", limit=1) is True
    assert await within_rate_limit(redis, "login_rate:otp:a", limit=1) is False
    # a different number is unaffected.
    assert await within_rate_limit(redis, "login_rate:otp:b", limit=1) is True
