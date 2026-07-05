"""Pending-voice-transcript scratch state (§5.6, product rule 2.2.3:
"确认对象是本人语言文稿"): holds one ASR transcript per member, awaiting
that same member's own confirm/re-record reply, before anything enters
the draft pipeline. Distinct from worker.state.drafts.DraftStore (post-
generation draft content) and worker.state.session.SessionStateMachine
(draft/confirm-task lifecycle) — this is an earlier, simpler stage with
no state machine of its own, just "does a pending transcript exist".
"""

import json
from typing import Any

from redis.asyncio import Redis

#: Long enough for someone to notice the reply and confirm/re-record,
#: short enough that a never-answered voice note doesn't linger forever.
TRANSCRIPT_TTL_SECONDS = 3600
_KEY_PREFIX = "voice_transcript:"


def transcript_key(member_id: str) -> str:
    return f"{_KEY_PREFIX}{member_id}"


class PendingTranscriptStore:
    def __init__(self, redis_main: Redis) -> None:
        self._redis = redis_main

    async def save(
        self,
        member_id: str,
        payload: dict[str, Any],
        *,
        ttl_seconds: int = TRANSCRIPT_TTL_SECONDS,
    ) -> None:
        await self._redis.set(transcript_key(member_id), json.dumps(payload), ex=ttl_seconds)

    async def get(self, member_id: str) -> dict[str, Any] | None:
        raw = await self._redis.get(transcript_key(member_id))
        return json.loads(raw) if raw is not None else None

    async def delete(self, member_id: str) -> None:
        await self._redis.delete(transcript_key(member_id))
