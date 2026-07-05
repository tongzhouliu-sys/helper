"""Voice message pipeline (§5.6, product rule 2.2.3): download -> Whisper
ASR -> low confidence asks for a re-record; otherwise the transcript is
sent back to the speaker, in their own language, for confirmation before
anything is translated or drafted ("先确认文字稿再翻译"). Once confirmed,
the transcript enters the exact same U1/U2 pipeline a typed message
would (F1's voice form) — this module adds no new generation logic of
its own, it only gates entry to worker.orchestrator on the speaker's own
confirmation of what was heard.
"""

import logging
from uuid import UUID

from prompts import PromptLoader
from pywa_async import WhatsApp
from schemas.enums import EventType
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.llm.client import LLMClient
from worker.orchestrator.context import assemble_context
from worker.orchestrator.draft import DraftGenerationResult, generate_draft
from worker.outbound import OutboundClient
from worker.speech.media import download_voice_media
from worker.speech.provider import ASR_CONFIDENCE_THRESHOLD, AsrResult, SpeechProvider
from worker.speech.transcript_store import PendingTranscriptStore
from worker.state.drafts import DraftStore

logger = logging.getLogger(__name__)

#: §5.6 low-confidence branch: ask for a re-record (or typed text)
#: instead of sending a possibly-garbled transcript back for confirmation.
RECORD_AGAIN_TEXT = "抱歉，没有听清楚，请重新录制语音，或直接输入文字。"

#: WhatsApp reply buttons cap at 3 (worker.outbound.MAX_REPLY_BUTTONS);
#: confirm/re-record only needs two.
CALLBACK_VOICE_CONFIRM = "voice_confirm"
CALLBACK_VOICE_RERECORD = "voice_rerecord"
VOICE_CONFIRM_BUTTONS: list[tuple[str, str]] = [
    (CALLBACK_VOICE_CONFIRM, "确认"),
    (CALLBACK_VOICE_RERECORD, "重新录制"),
]


class TranscriptNotFoundError(Exception):
    """No pending transcript for this member (e.g. past its TTL) at
    confirm time — nothing for the confirm button to act on."""


async def handle_inbound_voice(
    *,
    provider: SpeechProvider,
    wa_client: WhatsApp,
    outbound: OutboundClient,
    transcript_store: PendingTranscriptStore,
    media_id: str,
    member_id: str,
    wa_id: str,
    preferred_language: str,
    space_id: UUID,
    thread_id: UUID,
    speaker_role: str,
    target_lang: str,
) -> AsrResult:
    """§5.6 steps 1-2 (+ the confirmation send): download the voice note,
    transcribe it with the speaker's preferred language as a hint, and
    either ask for a re-record (low confidence) or save the pending
    transcript and send it back with confirm/re-record buttons.
    """
    audio_bytes = await download_voice_media(wa_client, media_id)
    result = await provider.asr(audio_bytes, language_hint=preferred_language)

    if result.confidence < ASR_CONFIDENCE_THRESHOLD:
        await outbound.send_text(wa_id, RECORD_AGAIN_TEXT)
        return result

    await transcript_store.save(
        member_id,
        {
            "text": result.text,
            "source_lang": result.detected_language,
            "space_id": str(space_id),
            "thread_id": str(thread_id),
            "speaker_role": speaker_role,
            "target_lang": target_lang,
        },
    )
    await outbound.send_buttons(wa_id, result.text, VOICE_CONFIRM_BUTTONS)
    return result


async def discard_pending_transcript(
    transcript_store: PendingTranscriptStore, member_id: str
) -> None:
    """ "重新录制" branch: drop the pending transcript so a fresh voice note
    starts clean rather than a stale one lingering for a later confirm."""
    await transcript_store.delete(member_id)


async def confirm_transcript_and_generate_draft(
    *,
    transcript_store: PendingTranscriptStore,
    draft_store: DraftStore,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    context_engine: AsyncEngine,
    member_id: str,
    draft_id: str,
    event_type: EventType,
    canonical_language: str,
) -> DraftGenerationResult:
    """ "确认" branch: the confirmed transcript — in the speaker's own
    language, per product rule 2.2.3 — becomes source_text for the same
    assemble_context()/generate_draft() pipeline a typed message drives
    (E2-T04/E2-T05). On success the draft is saved with the space_id/
    thread_id contract deliver() (E2-T08) requires; either way the
    pending transcript is consumed so a second confirm press can't
    resubmit it.
    """
    pending = await transcript_store.get(member_id)
    if pending is None:
        raise TranscriptNotFoundError(f"no pending transcript for member_id={member_id}")

    space_id = UUID(pending["space_id"])
    thread_id = UUID(pending["thread_id"])
    source_lang = pending["source_lang"]
    source_text = pending["text"]
    speaker_role = pending["speaker_role"]
    target_lang = pending["target_lang"]

    context = await assemble_context(
        context_engine,
        llm_client,
        prompt_loader,
        space_id=space_id,
        thread_id=thread_id,
        speaker_role=speaker_role,
        source_lang=source_lang,
        source_text=source_text,
        canonical_language=canonical_language,
        target_language=target_lang,
    )
    result = await generate_draft(
        llm_client,
        prompt_loader,
        context,
        event_type=event_type,
        speaker_role=speaker_role,
        source_lang=source_lang,
        source_text=source_text,
        target_lang=target_lang,
        space_id=str(space_id),
    )

    if result.success and result.draft is not None:
        await draft_store.save(
            member_id,
            draft_id,
            {
                "space_id": pending["space_id"],
                "thread_id": pending["thread_id"],
                "draft": result.draft.model_dump(mode="json"),
            },
        )
    await transcript_store.delete(member_id)
    return result
