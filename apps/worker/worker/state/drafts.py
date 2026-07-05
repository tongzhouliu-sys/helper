"""Draft private domain (§5.5 item 4, P5): draft content lives *only* at
`draft:{owner_member_id}:{draft_id}` on the redis-draft library (never
redis-main, never Postgres) with a 72h TTL. Cancel is a hard DEL, not a
soft "cancelled" flag — there must be nothing left to read afterward
(G4's "取消即销毁、不留痕").

U1 context assembly only ever reads the already-delivered event tables,
never this key space, so one party's draft is physically unreachable
from the other party's side (§5.5 item 4's "绝对隔离").
"""

import json
from typing import Any

from redis.asyncio import Redis

DRAFT_TTL_SECONDS = 72 * 3600
_KEY_PREFIX = "draft:"


def draft_key(owner_member_id: str, draft_id: str) -> str:
    return f"{_KEY_PREFIX}{owner_member_id}:{draft_id}"


class DraftStore:
    def __init__(self, redis_draft: Redis) -> None:
        self._redis = redis_draft

    async def save(
        self,
        owner_member_id: str,
        draft_id: str,
        payload: dict[str, Any],
        *,
        ttl_seconds: int = DRAFT_TTL_SECONDS,
    ) -> None:
        await self._redis.set(
            draft_key(owner_member_id, draft_id), json.dumps(payload), ex=ttl_seconds
        )

    async def get(self, owner_member_id: str, draft_id: str) -> dict[str, Any] | None:
        raw = await self._redis.get(draft_key(owner_member_id, draft_id))
        return json.loads(raw) if raw is not None else None

    async def exists(self, owner_member_id: str, draft_id: str) -> bool:
        return bool(await self._redis.exists(draft_key(owner_member_id, draft_id)))

    async def delete(self, owner_member_id: str, draft_id: str) -> None:
        await self._redis.delete(draft_key(owner_member_id, draft_id))
