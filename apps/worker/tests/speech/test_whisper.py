"""WhisperSpeechProvider ASR acceptance case (DEVELOPMENT_PLAN.md E3-T01):
language-hint-first with an auto-detect retry when the hinted pass comes
back under the confidence threshold, and TTS deferred to Azure (E3-T02).
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from worker.speech.provider import ASR_CONFIDENCE_THRESHOLD
from worker.speech.whisper import WhisperSpeechProvider


def _verbose_response(text: str, language: str, avg_logprobs: list[float]) -> SimpleNamespace:
    segments = [SimpleNamespace(avg_logprob=lp) for lp in avg_logprobs]
    return SimpleNamespace(text=text, language=language, segments=segments)


@pytest.fixture
def provider() -> WhisperSpeechProvider:
    return WhisperSpeechProvider(api_base="http://localhost:4000", api_key="sk-test")


async def test_asr_uses_language_hint_and_returns_high_confidence(
    provider: WhisperSpeechProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_mock = AsyncMock(
        return_value=_verbose_response("厨房台面还有油渍", "zh", [-0.05, -0.02])
    )
    monkeypatch.setattr(provider._client.audio.transcriptions, "create", create_mock)

    result = await provider.asr(b"audio-bytes", language_hint="zh")

    assert result.text == "厨房台面还有油渍"
    assert result.detected_language == "zh"
    assert result.confidence > ASR_CONFIDENCE_THRESHOLD
    create_mock.assert_awaited_once()
    assert create_mock.await_args.kwargs["language"] == "zh"
    assert create_mock.await_args.kwargs["response_format"] == "verbose_json"


async def test_asr_falls_back_to_auto_detect_when_hinted_pass_is_low_confidence(
    provider: WhisperSpeechProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_mock = AsyncMock(
        side_effect=[
            _verbose_response("garbled", "zh", [-3.0, -2.8]),  # hinted pass: low confidence
            _verbose_response("厨房台面还有油渍", "zh", [-0.05, -0.02]),  # auto-detect retry
        ]
    )
    monkeypatch.setattr(provider._client.audio.transcriptions, "create", create_mock)

    result = await provider.asr(b"audio-bytes", language_hint="zh")

    assert result.text == "厨房台面还有油渍"
    assert result.confidence > ASR_CONFIDENCE_THRESHOLD
    assert create_mock.await_count == 2
    assert create_mock.await_args_list[0].kwargs["language"] == "zh"
    assert "language" not in create_mock.await_args_list[1].kwargs


async def test_asr_stays_low_confidence_when_auto_detect_retry_also_fails(
    provider: WhisperSpeechProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_mock = AsyncMock(
        side_effect=[
            _verbose_response("garbled", "zh", [-3.0, -2.8]),
            _verbose_response("still garbled", "auto", [-3.2, -3.5]),
        ]
    )
    monkeypatch.setattr(provider._client.audio.transcriptions, "create", create_mock)

    result = await provider.asr(b"audio-bytes", language_hint="zh")

    assert result.confidence < ASR_CONFIDENCE_THRESHOLD
    assert create_mock.await_count == 2


async def test_asr_without_language_hint_skips_straight_to_auto_detect(
    provider: WhisperSpeechProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_mock = AsyncMock(return_value=_verbose_response("hello", "en", [-0.1]))
    monkeypatch.setattr(provider._client.audio.transcriptions, "create", create_mock)

    await provider.asr(b"audio-bytes", language_hint=None)

    create_mock.assert_awaited_once()
    assert "language" not in create_mock.await_args.kwargs


async def test_tts_is_not_implemented_by_whisper(provider: WhisperSpeechProvider) -> None:
    with pytest.raises(NotImplementedError):
        await provider.tts("hello", language="en")
