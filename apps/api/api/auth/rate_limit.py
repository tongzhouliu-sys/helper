"""Redis fixed-window rate limiter for the login surface (V1.1 §5:
"OTP/魔法链接限流"). Stops a spammer or brute-forcer from minting unbounded
OTP codes or magic links for a number — a legitimate login needs one.
"""

from redis.asyncio import Redis

#: At most this many OTP-or-link requests per number per window.
DEFAULT_LOGIN_LIMIT = 5
DEFAULT_LOGIN_WINDOW_SECONDS = 10 * 60


async def within_rate_limit(
    redis_main: Redis,
    key: str,
    *,
    limit: int = DEFAULT_LOGIN_LIMIT,
    window_seconds: int = DEFAULT_LOGIN_WINDOW_SECONDS,
) -> bool:
    """Increment the window counter for `key`; return False once it exceeds
    `limit`. The first hit sets the TTL, so the window is a fixed block that
    expires and resets."""
    count = int(await redis_main.incr(key))
    if count == 1:
        await redis_main.expire(key, window_seconds)
    return count <= limit
