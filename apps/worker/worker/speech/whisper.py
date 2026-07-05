"""Whisper ASR (§5.6): language-hint-first transcription with an
auto-detect retry when the hinted pass comes back under the confidence
threshold ("现实约束：...hint 失效时 auto 检测兜底" — SG's common code-mixed
speech is exactly the case where a fixed hint fights the actual
utterance). TTS is not Whisper's job here; Azure supplies it (E3-T02),
sharing this same SpeechProvider interface.
"""

import math

from openai import AsyncOpenAI

from worker.speech.provider import ASR_CONFIDENCE_THRESHOLD, AsrResult, SpeechProvider

DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_ASR_MODEL = "whisper-1"

#: OpenAI/Whisper picks the decoder partly from the upload filename's
#: extension, so the container mime must map to a matching name. Browser
#: MediaRecorder emits audio/webm (opus); WhatsApp voice notes are audio/ogg.
_MIME_TO_FILENAME = {
    "audio/ogg": "voice.ogg",
    "audio/webm": "voice.webm",
    "audio/mpeg": "voice.mp3",
    "audio/mp4": "voice.mp4",
    "audio/wav": "voice.wav",
}


def _filename_for_mime(mime_type: str) -> str:
    return _MIME_TO_FILENAME.get(mime_type, "voice.ogg")


def _confidence_from_segments(segments: list) -> float:  # type: ignore[type-arg]
    """Whisper's API has no single confidence scalar; avg_logprob per
    segment (a mean log-probability per token) is the closest proxy, so
    exp() maps it back into a (0, 1] likelihood-like score."""
    if not segments:
        return 0.0
    logprobs = [segment.avg_logprob for segment in segments]
    return math.exp(sum(logprobs) / len(logprobs))


class WhisperSpeechProvider(SpeechProvider):
    def __init__(
        self,
        api_base: str,
        api_key: str,
        *,
        model: str = DEFAULT_ASR_MODEL,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._client = AsyncOpenAI(base_url=api_base, api_key=api_key, timeout=timeout)
        self._model = model

    async def _transcribe(
        self, audio_bytes: bytes, *, language: str | None, mime_type: str = "audio/ogg"
    ) -> AsrResult:
        file = (_filename_for_mime(mime_type), audio_bytes, mime_type)
        if language is not None:
            response = await self._client.audio.transcriptions.create(
                file=file, model=self._model, response_format="verbose_json", language=language
            )
        else:
            response = await self._client.audio.transcriptions.create(
                file=file, model=self._model, response_format="verbose_json"
            )
        return AsrResult(
            text=response.text.strip(),
            confidence=_confidence_from_segments(response.segments or []),
            detected_language=response.language,
        )

    async def asr(
        self, audio_bytes: bytes, *, language_hint: str | None, mime_type: str = "audio/ogg"
    ) -> AsrResult:
        result = await self._transcribe(audio_bytes, language=language_hint, mime_type=mime_type)
        if result.confidence < ASR_CONFIDENCE_THRESHOLD and language_hint is not None:
            result = await self._transcribe(audio_bytes, language=None, mime_type=mime_type)
        return result

    async def tts(self, text: str, *, language: str) -> bytes:
        raise NotImplementedError("Whisper is ASR-only; TTS is Azure's job (E3-T02)")
