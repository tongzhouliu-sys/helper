"""PendingTranscriptStore acceptance case (DEVELOPMENT_PLAN.md E3-T01):
save/get/delete round-trip and the default TTL.
"""

import fakeredis
import pytest
from worker.speech.transcript_store import TRANSCRIPT_TTL_SECONDS, PendingTranscriptStore


@pytest.fixture
def store() -> PendingTranscriptStore:
    return PendingTranscriptStore(fakeredis.FakeAsyncRedis())


async def test_save_then_get_round_trips_payload(store: PendingTranscriptStore) -> None:
    await store.save("member-1", {"text": "厨房台面还有油渍", "source_lang": "zh"})

    payload = await store.get("member-1")

    assert payload == {"text": "厨房台面还有油渍", "source_lang": "zh"}


async def test_get_returns_none_when_absent(store: PendingTranscriptStore) -> None:
    assert await store.get("member-unknown") is None


async def test_delete_removes_the_pending_transcript(store: PendingTranscriptStore) -> None:
    await store.save("member-1", {"text": "x"})
    await store.delete("member-1")

    assert await store.get("member-1") is None


async def test_save_sets_the_default_ttl(store: PendingTranscriptStore) -> None:
    await store.save("member-1", {"text": "x"})

    ttl = await store._redis.ttl("voice_transcript:member-1")

    assert 0 < ttl <= TRANSCRIPT_TTL_SECONDS
