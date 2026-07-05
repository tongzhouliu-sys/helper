"""SSE stream assembly for GET /comm/stream (V1.1 §2.3, P10): Last-Event-ID
replay from the 24h ring buffer, then live pub/sub forwarding with a 25s
heartbeat. A member only ever streams their own `rt:{member_id}` channel —
the endpoint derives the channel from the authenticated session, so
cross-member subscription is structurally impossible (the visibility guard).

The key/channel formats are a cross-process wire contract with the worker
publisher (apps/worker/worker/realtime/publisher.py) — keep them in sync.
"""

import json
from collections.abc import AsyncIterator

from redis.asyncio import Redis

#: §2.3: heartbeat every 25s so proxies and clients keep the connection open.
HEARTBEAT_SECONDS = 25.0

#: Presence key kept alive while a stream is open, so the worker's Web Push
#: offline branch (E7-T11) only fires when no SSE connection exists. Format is
#: a contract with apps/worker/worker/channel/push.py — keep them in sync.
_PRESENCE_PREFIX = "sse_present:"
PRESENCE_TTL_SECONDS = 60


def _channel(member_id: str) -> str:
    return f"rt:{member_id}"


def _recent_key(member_id: str) -> str:
    return f"rt:recent:{member_id}"


def _presence_key(member_id: str) -> str:
    return f"{_PRESENCE_PREFIX}{member_id}"


def format_sse(payload: str) -> str:
    """Render a stored/published JSON payload as an SSE event block. The
    monotonic `id` becomes the SSE id (drives Last-Event-ID resumption) and
    `type` becomes the SSE event name."""
    data = json.loads(payload)
    return f"id: {data['id']}\nevent: {data['type']}\ndata: {payload}\n\n"


async def replay_recent(redis_main: Redis, member_id: str, last_event_id: int) -> list[str]:
    """Ring-buffer entries with id strictly greater than last_event_id, in
    order — the events a reconnecting client missed while disconnected."""
    raws = await redis_main.zrangebyscore(_recent_key(member_id), f"({last_event_id}", "+inf")
    return [format_sse(raw.decode() if isinstance(raw, bytes) else raw) for raw in raws]


async def sse_event_stream(
    redis_main: Redis,
    member_id: str,
    *,
    last_event_id: int | None = None,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
) -> AsyncIterator[str]:
    """The GET /comm/stream body: replay first (if resuming), then live
    forward from the member's own channel with periodic heartbeats. Cleans
    up the subscription when the client disconnects (generator closed)."""
    if last_event_id is not None:
        for chunk in await replay_recent(redis_main, member_id, last_event_id):
            yield chunk

    pubsub = redis_main.pubsub()
    await pubsub.subscribe(_channel(member_id))
    await redis_main.set(_presence_key(member_id), "1", ex=PRESENCE_TTL_SECONDS)
    try:
        while True:
            message = await pubsub.get_message(
                ignore_subscribe_messages=True, timeout=heartbeat_seconds
            )
            if message is None:
                # heartbeat doubles as a presence refresh.
                await redis_main.set(_presence_key(member_id), "1", ex=PRESENCE_TTL_SECONDS)
                yield ": heartbeat\n\n"
                continue
            data = message["data"]
            yield format_sse(data.decode() if isinstance(data, bytes) else data)
    finally:
        await pubsub.unsubscribe(_channel(member_id))
        await pubsub.aclose()  # type: ignore[no-untyped-call]
        await redis_main.delete(_presence_key(member_id))
