"""Web voice link (DEVELOPMENT_PLAN.md E7-T07): webm sample → ASR →
transcript parked → draft.transcript_ready published (V1.1 §6.3)."""

import json

import fakeredis
import pytest
from worker.realtime.publisher import realtime_recent_key
from worker.speech.provider import AsrResult
from worker.speech.transcript_store import PendingTranscriptStore
from worker.speech.web_voice import transcribe_web_voice


class _StubProvider:
    def __init__(self, result: AsrResult) -> None:
        self._result = result
        self.called_mime: str | None = None
        self.called_hint: str | None = None

    async def asr(
        self, audio_bytes: bytes, *, language_hint: str | None, mime_type: str = "audio/ogg"
    ) -> AsrResult:
        self.called_mime = mime_type
        self.called_hint = language_hint
        return self._result

    async def tts(self, text: str, *, language: str) -> bytes:  # pragma: no cover
        raise NotImplementedError


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


async def test_webm_voice_transcribes_parks_and_publishes(
    redis: fakeredis.FakeAsyncRedis,
) -> None:
    provider = _StubProvider(
        AsrResult(text="clean the kitchen", confidence=0.9, detected_language="en")
    )
    store = PendingTranscriptStore(redis)

    draft_id = await transcribe_web_voice(
        redis,
        provider,
        store,
        member_id="m1",
        audio_bytes=b"webm-opus-bytes",
        source_lang="en",
        thread_id="thread-1",
        space_id="space-1",
        mime_type="audio/webm",
    )

    # ASR was told this is webm (E7-T07: "ASR 接受 webm/opus 输入").
    assert provider.called_mime == "audio/webm"
    assert provider.called_hint == "en"

    parked = await store.get("m1")
    assert parked is not None
    assert parked["text"] == "clean the kitchen"
    assert parked["draft_id"] == draft_id
    assert parked["origin_channel"] == "web"

    buffered = await redis.zrangebyscore(realtime_recent_key("m1"), "-inf", "+inf")
    assert len(buffered) == 1
    payload = json.loads(buffered[0])
    assert payload["type"] == "draft.transcript_ready"
    assert payload["ref_id"] == draft_id
