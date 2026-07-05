"""Realtime publisher (V1.1 §2.3, P10). The worker publishes SSE-bound
events to the per-member pub/sub channel `rt:{member_id}` and appends them
to a 24h ring buffer (a sorted set scored by a monotonic id) so a
reconnecting client can resume from its Last-Event-ID.

Only the closed RealtimeEventType enum may be published — isomorphic with
the G6 active-messaging whitelist. Anything outside it is refused and
alerted (§2.3: "枚举之外禁止发布"), never silently dropped or sent.

The key/channel formats here are a cross-process wire contract with the api
SSE reader (apps/api/api/realtime/stream.py) — keep the two in sync.
"""

import json
import logging
from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import cast

from redis.asyncio import Redis
from schemas.enums import RealtimeEventType

logger = logging.getLogger(__name__)

#: Ring-buffer bounds: keep at most this many recent events per member, and
#: let the buffer key expire 24h after the last event (V1.1 §2.3).
RECENT_BUFFER_MAX = 1000
RECENT_BUFFER_TTL_SECONDS = 24 * 3600


def realtime_channel(member_id: str) -> str:
    return f"rt:{member_id}"


def realtime_recent_key(member_id: str) -> str:
    return f"rt:recent:{member_id}"


def _seq_key(member_id: str) -> str:
    return f"rt:seq:{member_id}"


class RealtimePublishError(Exception):
    """A publish was refused because its type is outside the closed
    RealtimeEventType enum (V1.1 §2.3, G6-isomorphic)."""


async def publish_realtime(
    redis_main: Redis,
    *,
    member_id: str,
    event_type: RealtimeEventType | str,
    ref_id: str,
    ts: datetime | None = None,
) -> int:
    """Publish one realtime event to `member_id` and record it in the ring
    buffer. Returns the monotonic event id used as the SSE `id:` field.
    Raises RealtimePublishError (and logs an ALERT) for a non-whitelisted
    type."""
    try:
        etype = RealtimeEventType(event_type)
    except ValueError as exc:
        logger.error("ALERT: realtime publish refused, type=%r not in closed enum", event_type)
        raise RealtimePublishError(f"{event_type!r} is not a RealtimeEventType") from exc

    event_id = int(await redis_main.incr(_seq_key(member_id)))
    payload = json.dumps(
        {
            "id": event_id,
            "type": etype.value,
            "ref_id": ref_id,
            "ts": (ts or datetime.now(UTC)).isoformat(),
        }
    )
    key = realtime_recent_key(member_id)
    await cast("Awaitable[int]", redis_main.zadd(key, {payload: event_id}))
    await cast("Awaitable[int]", redis_main.zremrangebyrank(key, 0, -(RECENT_BUFFER_MAX + 1)))
    await redis_main.expire(key, RECENT_BUFFER_TTL_SECONDS)
    await cast("Awaitable[int]", redis_main.publish(realtime_channel(member_id), payload))
    return event_id
