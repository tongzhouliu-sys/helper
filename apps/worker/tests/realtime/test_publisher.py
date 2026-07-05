"""Realtime publisher (DEVELOPMENT_PLAN.md E7-T05): fan-out + ring buffer,
and the closed-enum refusal (V1.1 §2.3)."""

import asyncio
import json
import logging

import fakeredis
import pytest
from schemas.enums import RealtimeEventType
from worker.realtime.publisher import (
    RealtimePublishError,
    publish_realtime,
    realtime_channel,
    realtime_recent_key,
)


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


async def test_publish_records_in_buffer_and_fans_out(redis: fakeredis.FakeAsyncRedis) -> None:
    pubsub = redis.pubsub()
    await pubsub.subscribe(realtime_channel("m1"))
    await asyncio.sleep(0.01)
    await pubsub.get_message(timeout=0.1)  # drain the subscribe confirmation

    event_id = await publish_realtime(
        redis, member_id="m1", event_type=RealtimeEventType.EVENT_DELIVERED, ref_id="evt-1"
    )
    assert event_id == 1

    stored = await redis.zrangebyscore(realtime_recent_key("m1"), "-inf", "+inf")
    assert len(stored) == 1
    payload = json.loads(stored[0])
    assert payload == {
        "id": 1,
        "type": "event.delivered",
        "ref_id": "evt-1",
        "ts": payload["ts"],
    }

    received = None
    for _ in range(10):
        received = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.2)
        if received is not None:
            break
        await asyncio.sleep(0.02)
    assert received is not None
    assert json.loads(received["data"])["ref_id"] == "evt-1"


async def test_event_ids_are_monotonic_per_member(redis: fakeredis.FakeAsyncRedis) -> None:
    first = await publish_realtime(
        redis, member_id="m1", event_type=RealtimeEventType.TASK_CREATED, ref_id="t1"
    )
    second = await publish_realtime(
        redis, member_id="m1", event_type=RealtimeEventType.TASK_RESOLVED, ref_id="t1"
    )
    assert (first, second) == (1, 2)


async def test_publish_outside_closed_enum_is_refused_and_alerted(
    redis: fakeredis.FakeAsyncRedis, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.ERROR), pytest.raises(RealtimePublishError):
        await publish_realtime(redis, member_id="m1", event_type="operational.reminder", ref_id="x")
    assert any("ALERT" in record.message for record in caplog.records)
    # nothing was buffered or published for the rejected type.
    assert await redis.zcard(realtime_recent_key("m1")) == 0
