"""SSE stream assembly (DEVELOPMENT_PLAN.md E7-T05): Last-Event-ID replay
from the ring buffer, live forwarding, and heartbeats (V1.1 §2.3)."""

import asyncio
import json

import fakeredis
import pytest
from api.realtime.stream import replay_recent, sse_event_stream


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


def _payload(event_id: int, event_type: str, ref_id: str) -> str:
    return json.dumps(
        {"id": event_id, "type": event_type, "ref_id": ref_id, "ts": "2026-07-05T00:00:00Z"}
    )


async def _seed_buffer(redis: fakeredis.FakeAsyncRedis, member_id: str, ids: list[int]) -> None:
    for i in ids:
        await redis.zadd(f"rt:recent:{member_id}", {_payload(i, "event.delivered", f"e{i}"): i})


async def test_replay_returns_only_events_after_last_id(redis: fakeredis.FakeAsyncRedis) -> None:
    await _seed_buffer(redis, "m1", [1, 2, 3])
    chunks = await replay_recent(redis, "m1", 1)
    assert len(chunks) == 2
    assert chunks[0].startswith("id: 2\nevent: event.delivered\n")
    assert "id: 3" in chunks[1]


async def test_replay_from_zero_returns_all(redis: fakeredis.FakeAsyncRedis) -> None:
    await _seed_buffer(redis, "m1", [1, 2])
    assert len(await replay_recent(redis, "m1", 0)) == 2


async def test_stream_replays_then_forwards_live_events(redis: fakeredis.FakeAsyncRedis) -> None:
    await _seed_buffer(redis, "m1", [7])
    stream = sse_event_stream(redis, "m1", last_event_id=6, heartbeat_seconds=0.5)

    collected: list[str] = []

    async def _drain() -> None:
        async for chunk in stream:
            if chunk.startswith(":"):
                continue  # skip heartbeats
            collected.append(chunk)
            if len(collected) == 2:
                return

    task = asyncio.create_task(_drain())
    await asyncio.sleep(0.05)  # let the replayed chunk flush + the subscribe land
    await redis.publish("rt:m1", _payload(8, "task.created", "t8"))
    await asyncio.wait_for(task, timeout=3)

    assert "id: 7" in collected[0]  # replayed
    assert "event: task.created" in collected[1] and "id: 8" in collected[1]  # live


async def test_stream_emits_heartbeat_when_idle(redis: fakeredis.FakeAsyncRedis) -> None:
    stream = sse_event_stream(redis, "m1", heartbeat_seconds=0.02)
    first = await asyncio.wait_for(anext(stream), timeout=2)
    assert first == ": heartbeat\n\n"
    await stream.aclose()
