"""Azure Cognitive Services TTS (§5.6): REST speech-synthesis endpoint
(no native Azure SDK dependency needed — a plain SSML POST, consistent
with this codebase's preference for thin HTTP clients over vendor SDKs),
voice-per-language mapping (zh/en this task; tl/id land in E6-T01). ASR
is not this provider's job — Whisper supplies it (E3-T01); both
implement the same SpeechProvider interface so either half can be
swapped without touching orchestration code.
"""

from xml.sax.saxutils import escape

import httpx

from worker.speech.provider import AsrResult, SpeechProvider

DEFAULT_TIMEOUT_SECONDS = 30.0
_ENDPOINT_TEMPLATE = "https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"

#: §5.6 / D4 voice-per-language map. zh/en shipped in E3-T02; fil-PH / id-ID
#: added in E6-T01 to complete the four-language set.
VOICE_BY_LANGUAGE = {
    "zh": "zh-CN-XiaoxiaoNeural",
    "en": "en-US-JennyNeural",
    "tl": "fil-PH-BlessicaNeural",
    "id": "id-ID-GadisNeural",
}

#: mp3 keeps the output small for WhatsApp's audio-message size limits;
#: audio/mpeg is one of WhatsApp Cloud API's supported outbound audio types.
OUTPUT_FORMAT = "audio-16khz-64kbitrate-mono-mp3"
AUDIO_MIME_TYPE = "audio/mpeg"


class UnsupportedTtsLanguageError(Exception):
    """No voice mapped for this language yet (tl/id land in E6-T01)."""


class AzureSpeechProvider(SpeechProvider):
    def __init__(
        self, *, region: str, subscription_key: str, timeout: float = DEFAULT_TIMEOUT_SECONDS
    ) -> None:
        self._endpoint = _ENDPOINT_TEMPLATE.format(region=region)
        self._subscription_key = subscription_key
        self._client = httpx.AsyncClient(timeout=timeout)

    async def asr(
        self, audio_bytes: bytes, *, language_hint: str | None, mime_type: str = "audio/ogg"
    ) -> AsrResult:
        raise NotImplementedError("Azure is TTS-only here; ASR is Whisper's job (E3-T01)")

    async def tts(self, text: str, *, language: str) -> bytes:
        voice = VOICE_BY_LANGUAGE.get(language)
        if voice is None:
            raise UnsupportedTtsLanguageError(f"no TTS voice mapped for language={language!r}")

        ssml = (
            f'<speak version="1.0" xml:lang="{language}">'
            f'<voice name="{voice}">{escape(text)}</voice></speak>'
        )
        response = await self._client.post(
            self._endpoint,
            content=ssml.encode("utf-8"),
            headers={
                "Ocp-Apim-Subscription-Key": self._subscription_key,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": OUTPUT_FORMAT,
            },
        )
        response.raise_for_status()
        return response.content
