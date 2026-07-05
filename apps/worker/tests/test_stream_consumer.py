"""FIFO-within-a-member acceptance case (DEVELOPMENT_PLAN.md E1-T08)."""

import asyncio

import pytest
from redis.asyncio import Redis
from worker.stream_consumer import (
    consume_stream_once,
    discover_inbox_streams,
    get_last_inbound,
    record_last_inbound,
    wa_id_from_stream_key,
)


def test_wa_id_from_stream_key() -> None:
    assert wa_id_from_stream_key("inbox:6591234567") == "6591234567"


async def test_consume_stream_once_processes_entries_in_fifo_order(redis: Redis) -> None:
    stream_key = "inbox:6591234567"
    for i in range(5):
        await redis.xadd(stream_key, {"seq": str(i)})

    seen: list[int] = []

    async def handler(fields: dict[bytes, bytes]) -> None:
        seen.append(int(fields[b"seq"]))

    processed = await consume_stream_once(redis, stream_key, "worker-1", handler)

    assert processed == 5
    assert seen == [0, 1, 2, 3, 4]


async def test_consume_stream_once_does_not_reprocess_acked_entries(redis: Redis) -> None:
    stream_key = "inbox:6591234567"
    await redis.xadd(stream_key, {"seq": "0"})

    calls = 0

    async def handler(_fields: dict[bytes, bytes]) -> None:
        nonlocal calls
        calls += 1

    first_pass = await consume_stream_once(redis, stream_key, "worker-1", handler)
    second_pass = await consume_stream_once(redis, stream_key, "worker-1", handler)

    assert first_pass == 1
    assert second_pass == 0
    assert calls == 1


async def test_consume_stream_once_returns_zero_for_empty_stream(redis: Redis) -> None:
    async def handler(_fields: dict[bytes, bytes]) -> None:
        pass

    processed = await consume_stream_once(redis, "inbox:nobody", "worker-1", handler)
    assert processed == 0


async def test_consume_stream_once_records_last_inbound_time(redis: Redis) -> None:
    stream_key = "inbox:6591234567"
    await redis.xadd(stream_key, {"seq": "0"})

    async def handler(_fields: dict[bytes, bytes]) -> None:
        pass

    assert await get_last_inbound(redis, "6591234567") is None
    await consume_stream_once(redis, stream_key, "worker-1", handler)
    assert await get_last_inbound(redis, "6591234567") is not None


async def test_record_and_get_last_inbound_round_trip(redis: Redis) -> None:
    await record_last_inbound(redis, "659999", now=1_700_000_000.0)
    assert await get_last_inbound(redis, "659999") == 1_700_000_000.0


async def test_discover_inbox_streams_finds_only_inbox_keys(redis: Redis) -> None:
    await redis.xadd("inbox:aaa", {"seq": "0"})
    await redis.xadd("inbox:bbb", {"seq": "0"})
    await redis.set("member:last_inbound:aaa", "123")

    streams = await discover_inbox_streams(redis)
    assert set(streams) == {"inbox:aaa", "inbox:bbb"}


async def test_two_members_streams_are_consumed_independently(redis: Redis) -> None:
    """Cross-member parallelism: each stream keeps its own FIFO order and
    one member's entries don't leak into another's handler calls."""
    await redis.xadd("inbox:aaa", {"who": "aaa", "seq": "0"})
    await redis.xadd("inbox:aaa", {"who": "aaa", "seq": "1"})
    await redis.xadd("inbox:bbb", {"who": "bbb", "seq": "0"})

    seen_by_member: dict[str, list[int]] = {"aaa": [], "bbb": []}

    async def make_handler(name: str):
        async def handler(fields: dict[bytes, bytes]) -> None:
            seen_by_member[name].append(int(fields[b"seq"]))

        return handler

    await asyncio.gather(
        consume_stream_once(redis, "inbox:aaa", "worker-1", await make_handler("aaa")),
        consume_stream_once(redis, "inbox:bbb", "worker-1", await make_handler("bbb")),
    )

    assert seen_by_member["aaa"] == [0, 1]
    assert seen_by_member["bbb"] == [0]


@pytest.mark.parametrize("count_hint", [1, 2])
async def test_consume_stream_once_respects_count(redis: Redis, count_hint: int) -> None:
    for i in range(3):
        await redis.xadd("inbox:x", {"seq": str(i)})

    seen: list[int] = []

    async def handler(fields: dict[bytes, bytes]) -> None:
        seen.append(int(fields[b"seq"]))

    processed = await consume_stream_once(redis, "inbox:x", "worker-1", handler, count=count_hint)
    assert processed == count_hint
    assert seen == list(range(count_hint))
