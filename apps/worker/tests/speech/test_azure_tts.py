"""Azure TTS acceptance case (DEVELOPMENT_PLAN.md E3-T02): SSML synthesis
request per the zh/en voice mapping, and ASR staying Whisper's job.
"""

import httpx
import pytest
from worker.speech.azure_tts import (
    AUDIO_MIME_TYPE,
    VOICE_BY_LANGUAGE,
    AzureSpeechProvider,
    UnsupportedTtsLanguageError,
)


@pytest.fixture
def provider() -> AzureSpeechProvider:
    return AzureSpeechProvider(region="southeastasia", subscription_key="test-key")


def _fake_mp3_response() -> httpx.Response:
    return httpx.Response(200, content=b"fake-mp3-bytes", request=httpx.Request("POST", "http://x"))


@pytest.mark.parametrize("language", ["zh", "en"])
async def test_tts_posts_ssml_for_the_mapped_voice_and_returns_audio_bytes(
    provider: AzureSpeechProvider, monkeypatch: pytest.MonkeyPatch, language: str
) -> None:
    captured: dict[str, object] = {}

    async def fake_post(url: str, *, content: bytes, headers: dict[str, str]) -> httpx.Response:
        captured["url"] = url
        captured["content"] = content
        captured["headers"] = headers
        return _fake_mp3_response()

    monkeypatch.setattr(provider._client, "post", fake_post)

    result = await provider.tts("厨房台面还有油渍", language=language)

    assert result == b"fake-mp3-bytes"
    assert "southeastasia" in str(captured["url"])
    body = captured["content"].decode("utf-8")  # type: ignore[union-attr]
    assert VOICE_BY_LANGUAGE[language] in body
    assert "厨房台面还有油渍" in body
    headers = captured["headers"]
    assert headers["Ocp-Apim-Subscription-Key"] == "test-key"  # type: ignore[index]


async def test_tts_escapes_ssml_special_characters(
    provider: AzureSpeechProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, object] = {}

    async def fake_post(url: str, *, content: bytes, headers: dict[str, str]) -> httpx.Response:
        captured["content"] = content
        return _fake_mp3_response()

    monkeypatch.setattr(provider._client, "post", fake_post)

    await provider.tts("A & B <test>", language="en")

    body = captured["content"].decode("utf-8")  # type: ignore[union-attr]
    assert "A &amp; B &lt;test&gt;" in body


async def test_tts_rejects_unmapped_language(provider: AzureSpeechProvider) -> None:
    # tl/id are mapped as of E6-T01; only a language outside the set is unmapped.
    with pytest.raises(UnsupportedTtsLanguageError):
        await provider.tts("hello", language="ja")


async def test_tts_raises_for_non_2xx_response(
    provider: AzureSpeechProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_post(url: str, *, content: bytes, headers: dict[str, str]) -> httpx.Response:
        return httpx.Response(401, request=httpx.Request("POST", url))

    monkeypatch.setattr(provider._client, "post", fake_post)

    with pytest.raises(httpx.HTTPStatusError):
        await provider.tts("hello", language="en")


async def test_asr_is_not_implemented_by_azure(provider: AzureSpeechProvider) -> None:
    with pytest.raises(NotImplementedError):
        await provider.asr(b"audio-bytes", language_hint="en")


def test_audio_mime_type_is_mpeg() -> None:
    assert AUDIO_MIME_TYPE == "audio/mpeg"
