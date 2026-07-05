"""SpeechProvider abstraction (§5.6): asr/tts behind one interface so the
concrete engine (Whisper for ASR, Azure for TTS — "Whisper/Azure 为首发
实现，切换零业务改动") can change without touching orchestration code.
"""

from dataclasses import dataclass
from typing import Protocol

#: Below this, a transcript is unreliable enough that a human should
#: re-record rather than have a garbled transcript sent back for
#: confirmation (§5.6 low-confidence branch). Shared between provider
#: implementations' own hint-then-auto-detect retry policy (e.g.
#: worker.speech.whisper) and the pipeline's re-record policy
#: (worker.speech.pipeline) — one number, one place.
ASR_CONFIDENCE_THRESHOLD = 0.6


@dataclass(frozen=True)
class AsrResult:
    text: str
    confidence: float
    detected_language: str


class SpeechProvider(Protocol):
    async def asr(
        self, audio_bytes: bytes, *, language_hint: str | None, mime_type: str = "audio/ogg"
    ) -> AsrResult:
        """`mime_type` labels the input container (WhatsApp voice notes are
        audio/ogg; browser MediaRecorder is audio/webm, E7-T07)."""
        ...

    async def tts(self, text: str, *, language: str) -> bytes: ...
