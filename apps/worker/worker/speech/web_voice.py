"""Web-sourced voice → the existing transcript→confirm→translate loop
(V1.1 §6.3, reusing E3-T01). A browser records webm/opus and uploads it via
a presigned URL; this runs ASR (webm-aware), parks the transcript for the
member's own confirmation (PendingTranscriptStore, same as the WhatsApp
voice path), and publishes draft.transcript_ready so the SPA shows the
editable own-language transcript. Confirmation → generation is E7-T08; the
"confirm before translating" rule (§5.6) is preserved — nothing is
translated or generated here.
"""

import logging
import uuid

from redis.asyncio import Redis
from schemas.enums import RealtimeEventType

from worker.realtime.publisher import publish_realtime
from worker.speech.provider import SpeechProvider
from worker.speech.transcript_store import PendingTranscriptStore

logger = logging.getLogger(__name__)


async def transcribe_web_voice(
    redis_main: Redis,
    provider: SpeechProvider,
    transcript_store: PendingTranscriptStore,
    *,
    member_id: str,
    audio_bytes: bytes,
    source_lang: str,
    thread_id: str,
    space_id: str,
    mime_type: str = "audio/webm",
) -> str:
    """ASR the uploaded web voice, park the transcript, and publish
    draft.transcript_ready. Returns the draft id the SPA fetches. The
    confidence rides the transcript so the UI can offer a re-record on a
    low-confidence result (the Web analogue of §5.6's re-record branch)."""
    result = await provider.asr(audio_bytes, language_hint=source_lang, mime_type=mime_type)

    draft_id = str(uuid.uuid4())
    await transcript_store.save(
        member_id,
        {
            "draft_id": draft_id,
            "text": result.text,
            "source_lang": source_lang,
            "confidence": result.confidence,
            "thread_id": thread_id,
            "space_id": space_id,
            "origin_channel": "web",
        },
    )
    await publish_realtime(
        redis_main,
        member_id=member_id,
        event_type=RealtimeEventType.DRAFT_TRANSCRIPT_READY,
        ref_id=draft_id,
    )
    logger.info(
        "web voice transcribed member_id=%s draft_id=%s confidence=%.2f",
        member_id,
        draft_id,
        result.confidence,
    )
    return draft_id
