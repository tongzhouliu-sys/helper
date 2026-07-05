"""One-time magic-link login token (V1.1 §5, helper-facing primarily): the
user requests a link from the Web login page and the system sends a one-tap
login link over WhatsApp. This is a user-initiated login flow (the user
asked for it in the browser), not a proactive system message, so it doesn't
consume an active-messaging template slot (§5). The token is random,
short-lived, and consumed on first use so a leaked link can't be replayed.
"""

import secrets

from redis.asyncio import Redis

MAGIC_LINK_TTL_SECONDS = 10 * 60
_MAGIC_LINK_KEY_PREFIX = "web_magic_link:"


def _magic_link_key(token: str) -> str:
    return f"{_MAGIC_LINK_KEY_PREFIX}{token}"


def generate_magic_link_token() -> str:
    return secrets.token_urlsafe(32)


async def issue_magic_link(
    redis_main: Redis, wa_id: str, *, ttl_seconds: int = MAGIC_LINK_TTL_SECONDS
) -> str:
    token = generate_magic_link_token()
    await redis_main.set(_magic_link_key(token), wa_id, ex=ttl_seconds)
    return token


async def consume_magic_link(redis_main: Redis, token: str) -> str | None:
    """Atomic read-and-delete (GETDEL): returns the bound wa_id and consumes
    the token, so a second click or a replay finds nothing and fails."""
    raw = await redis_main.getdel(_magic_link_key(token))
    if raw is None:
        return None
    return raw.decode() if isinstance(raw, bytes) else raw
