"""Per-member inbox Stream consumption (§2.3): FIFO within one member's
stream, parallel across members, last-inbound-time recorded on consume.

Uses a Redis consumer group (not an in-memory cursor) so the "last
delivered" position survives a worker restart. Entries within one XREADGROUP
batch are handled strictly in order — awaiting each handler call before
acking and moving to the next — which is what gives FIFO-within-a-member;
independent asyncio tasks, one per stream (run_dispatcher), give
parallelism across members.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import ResponseError

logger = logging.getLogger(__name__)

INBOX_STREAM_PREFIX = "inbox:"
LAST_INBOUND_KEY_PREFIX = "member:last_inbound:"
CONSUMER_GROUP = "worker"

EnvelopeHandler = Callable[[dict[bytes, bytes]], Awaitable[None]]


def wa_id_from_stream_key(stream_key: str) -> str:
    return stream_key.removeprefix(INBOX_STREAM_PREFIX)


async def _ensure_group(redis: Redis, stream_key: str) -> None:
    try:
        await redis.xgroup_create(stream_key, CONSUMER_GROUP, id="0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


async def record_last_inbound(redis: Redis, wa_id: str, *, now: float | None = None) -> None:
    timestamp = now if now is not None else time.time()
    await redis.set(f"{LAST_INBOUND_KEY_PREFIX}{wa_id}", timestamp)


async def get_last_inbound(redis: Redis, wa_id: str) -> float | None:
    value = await redis.get(f"{LAST_INBOUND_KEY_PREFIX}{wa_id}")
    return float(value) if value is not None else None


async def consume_stream_once(
    redis: Redis,
    stream_key: str,
    consumer_name: str,
    handler: EnvelopeHandler,
    *,
    count: int = 10,
) -> int:
    """Read and process up to `count` pending entries from one stream, in
    order. Returns the number processed (0 means nothing was waiting).
    """
    await _ensure_group(redis, stream_key)
    response = await redis.xreadgroup(CONSUMER_GROUP, consumer_name, {stream_key: ">"}, count=count)
    if not response:
        return 0

    processed = 0
    for _key, entries in response:
        for entry_id, fields in entries:
            await handler(fields)
            await redis.xack(stream_key, CONSUMER_GROUP, entry_id)
            processed += 1

    if processed:
        await record_last_inbound(redis, wa_id_from_stream_key(stream_key))

    return processed


async def discover_inbox_streams(redis: Redis) -> list[str]:
    keys: list[str] = []
    cursor = 0
    while True:
        cursor, batch = await redis.scan(cursor=cursor, match=f"{INBOX_STREAM_PREFIX}*", count=100)
        keys.extend(key.decode() if isinstance(key, bytes) else key for key in batch)
        if not cursor:
            break
    return keys


async def consume_stream_forever(
    redis: Redis,
    stream_key: str,
    consumer_name: str,
    handler: EnvelopeHandler,
    *,
    poll_interval_seconds: float = 1.0,
) -> None:
    while True:
        processed = await consume_stream_once(redis, stream_key, consumer_name, handler)
        if not processed:
            await asyncio.sleep(poll_interval_seconds)


async def run_dispatcher(
    redis: Redis,
    handler: EnvelopeHandler,
    *,
    consumer_name: str = "worker-1",
    discovery_interval_seconds: float = 5.0,
    poll_interval_seconds: float = 1.0,
) -> None:
    """Discovers inbox:{wa_id} streams and keeps one dedicated FIFO consumer
    task running per member, so members are consumed in parallel with
    each other while staying strictly ordered within themselves.
    """
    active_tasks: dict[str, asyncio.Task[Any]] = {}
    try:
        while True:
            for stream_key in await discover_inbox_streams(redis):
                if stream_key not in active_tasks or active_tasks[stream_key].done():
                    active_tasks[stream_key] = asyncio.create_task(
                        consume_stream_forever(
                            redis,
                            stream_key,
                            consumer_name,
                            handler,
                            poll_interval_seconds=poll_interval_seconds,
                        )
                    )
            await asyncio.sleep(discovery_interval_seconds)
    finally:
        for task in active_tasks.values():
            task.cancel()
