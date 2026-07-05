"""Console session tokens, step 2 (§7.2): an opaque bearer token issued
once OTP verification succeeds, resolving back to (member_id, space_id)
for every subsequent console request. Deliberately not a JWT — there is
nothing here a client needs to decode locally, so an opaque token plus a
server-side Redis lookup is the smaller, equally-secure mechanism (and
it's revocable by deletion, which a self-contained JWT isn't).
"""

import json
import secrets
from typing import TypedDict
from uuid import UUID

from redis.asyncio import Redis

SESSION_TTL_SECONDS = 24 * 3600
_SESSION_KEY_PREFIX = "console_session:"


class SessionData(TypedDict):
    member_id: str
    space_id: str


def _session_key(token: str) -> str:
    return f"{_SESSION_KEY_PREFIX}{token}"


async def create_session(
    redis_main: Redis,
    *,
    member_id: UUID,
    space_id: UUID,
    ttl_seconds: int = SESSION_TTL_SECONDS,
) -> str:
    token = secrets.token_urlsafe(32)
    data: SessionData = {"member_id": str(member_id), "space_id": str(space_id)}
    await redis_main.set(_session_key(token), json.dumps(data), ex=ttl_seconds)
    return token


async def get_session(redis_main: Redis, token: str) -> SessionData | None:
    raw = await redis_main.get(_session_key(token))
    if raw is None:
        return None
    data = json.loads(raw)
    return SessionData(member_id=data["member_id"], space_id=data["space_id"])


async def delete_session(redis_main: Redis, token: str) -> None:
    """Invalidate an access token immediately (logout / global revoke,
    E7-T04). Idempotent: deleting an already-gone token is a no-op."""
    await redis_main.delete(_session_key(token))
