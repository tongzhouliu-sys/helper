"""Live conversation wiring (M5.1): connects an inbound WhatsApp message
from a bound member to the orchestration pipeline that E2/E3 built and
tested in isolation. Text → U1 intent normalization → U2 draft → saved to
the draft domain → sent back with the send/modify/cancel buttons; voice →
ASR → transcript-confirm loop (which, on confirm, joins the same draft
path). The send/modify/voice-confirm buttons are handled by the api and
enqueue the arq entrypoints in worker.conversation_jobs.

Known simplification (documented, M5.1): event_type defaults to
issue_request — the orchestration layer never built an event-type
classifier, and U1 returns a normalized intent, not a type. Owner
issue-reporting is the dominant F1 case; recognition/clarification typing
is a later refinement.
"""

import logging
import uuid
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from prompts import PromptLoader
from pywa_async import WhatsApp
from schemas.drafts import InboundMessageType, WebhookEnvelope
from schemas.enums import EventType, SessionState
from sqlalchemy import RowMapping, select
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.llm.client import LLMClient
from worker.orchestrator.context import assemble_context
from worker.orchestrator.delivery import send_draft_conflict_prompt, send_draft_for_confirmation
from worker.orchestrator.draft import generate_draft
from worker.outbound import OutboundClient
from worker.speech.pipeline import handle_inbound_voice
from worker.speech.provider import SpeechProvider
from worker.speech.transcript_store import PendingTranscriptStore
from worker.state.drafts import DraftStore
from worker.state.session import DraftConflict, SessionStateMachine
from worker.tables import household_space, member

logger = logging.getLogger(__name__)

_COUNTERPART_ROLE = {"owner": "helper", "helper": "owner"}
_CLARIFY_FALLBACK = "能否再具体说明一下？"


@dataclass
class ConversationDeps:
    """Everything the live dispatch handler needs, assembled once at
    startup (worker.tasks.startup) and passed to the handler."""

    engine: AsyncEngine
    llm_client: LLMClient
    prompt_loader: PromptLoader
    draft_store: DraftStore
    session: SessionStateMachine
    transcript_store: PendingTranscriptStore
    outbound: OutboundClient
    wa_client: WhatsApp
    speech_provider: SpeechProvider | None


async def _resolve_direction(
    engine: AsyncEngine, *, space_id: UUID, speaker_role: str
) -> tuple[str, str]:
    """Return (target_lang, canonical_language): the counterpart's language
    and the space's canonical language, for U2 generation."""
    counterpart_role = _COUNTERPART_ROLE.get(speaker_role)
    async with engine.connect() as conn:
        space = (
            (await conn.execute(select(household_space).where(household_space.c.id == space_id)))
            .mappings()
            .one()
        )
        recipient = (
            (
                await conn.execute(
                    select(member).where(
                        member.c.space_id == space_id,
                        member.c.role == counterpart_role,
                        member.c.status == "active",
                    )
                )
            )
            .mappings()
            .first()
        )
    target_lang = recipient["preferred_language"] if recipient else space["canonical_language"]
    return target_lang, space["canonical_language"]


async def handle_inbound_text(deps: ConversationDeps, member_row: RowMapping, text: str) -> None:
    """F1/F2 initiator path: normalized intent → draft → confirmation."""
    member_id = str(member_row["id"])
    space_id = member_row["space_id"]
    speaker_role = member_row["role"]
    source_lang = member_row["preferred_language"]
    wa_id = member_row["wa_id"]

    snapshot = await deps.session.get_state(member_id)
    if snapshot.state is SessionState.DRAFT_PENDING and snapshot.draft_id:
        # A draft is already awaiting a button; a new message is a conflict.
        await send_draft_conflict_prompt(deps.outbound, wa_id, snapshot.draft_id)
        return

    target_lang, canonical_language = await _resolve_direction(
        deps.engine, space_id=space_id, speaker_role=speaker_role
    )
    thread_id = uuid.uuid4()

    # U1 intent normalization happens inside assemble_context (it drives
    # retrieval); the original text stays the draft's source_text.
    context = await assemble_context(
        deps.engine,
        deps.llm_client,
        deps.prompt_loader,
        space_id=space_id,
        thread_id=thread_id,
        speaker_role=speaker_role,
        source_lang=source_lang,
        source_text=text,
        canonical_language=canonical_language,
        target_language=target_lang,
    )
    if context.normalized_intent.is_ambiguous:
        # §5.1-U1: ambiguous → ask, don't guess. No draft, session untouched.
        await deps.outbound.send_text(
            wa_id, context.normalized_intent.clarifying_question or _CLARIFY_FALLBACK
        )
        return

    generation = await generate_draft(
        deps.llm_client,
        deps.prompt_loader,
        context,
        event_type=EventType.ISSUE_REQUEST,
        speaker_role=speaker_role,
        source_lang=source_lang,
        source_text=text,
        target_lang=target_lang,
        space_id=str(space_id),
    )

    draft_id = str(uuid.uuid4())
    try:
        await deps.session.begin_draft(member_id, draft_id)
    except DraftConflict as conflict:
        existing = conflict.snapshot.draft_id or draft_id
        await send_draft_conflict_prompt(deps.outbound, wa_id, existing)
        return

    payload: dict[str, Any] = {
        "space_id": str(space_id),
        "thread_id": str(thread_id),
        "raw_inputs": [text],
        "event_type": EventType.ISSUE_REQUEST.value,
        "speaker_role": speaker_role,
        "source_lang": source_lang,
        "target_lang": target_lang,
        "canonical_language": canonical_language,
    }
    if generation.success and generation.draft is not None:
        payload["draft"] = generation.draft.model_dump(mode="json")
    await deps.draft_store.save(member_id, draft_id, payload)

    await send_draft_for_confirmation(deps.outbound, wa_id, generation)
    logger.info("draft generated for member_id=%s draft_id=%s", member_id, draft_id)


async def handle_inbound_audio(
    deps: ConversationDeps, member_row: RowMapping, media_id: str
) -> None:
    """F2/voice path: download → ASR → transcript-confirm buttons. The
    confirm button (api) enqueues confirm_transcript, which joins the draft
    path. Without an ASR provider configured, ask the sender to type."""
    member_id = str(member_row["id"])
    space_id = member_row["space_id"]
    speaker_role = member_row["role"]
    wa_id = member_row["wa_id"]

    if deps.speech_provider is None:
        await deps.outbound.send_text(wa_id, "语音暂不可用，请直接输入文字。")
        return

    target_lang, _canonical = await _resolve_direction(
        deps.engine, space_id=space_id, speaker_role=speaker_role
    )
    await handle_inbound_voice(
        provider=deps.speech_provider,
        wa_client=deps.wa_client,
        outbound=deps.outbound,
        transcript_store=deps.transcript_store,
        media_id=media_id,
        member_id=member_id,
        wa_id=wa_id,
        preferred_language=member_row["preferred_language"],
        space_id=space_id,
        thread_id=uuid.uuid4(),
        speaker_role=speaker_role,
        target_lang=target_lang,
    )


async def route_envelope(
    deps: ConversationDeps, member_row: RowMapping, envelope: WebhookEnvelope
) -> None:
    """Route a bound member's inbound content to the right handler."""
    if envelope.message_type is InboundMessageType.TEXT and envelope.text:
        await handle_inbound_text(deps, member_row, envelope.text)
    elif envelope.message_type is InboundMessageType.AUDIO and envelope.media_id:
        await handle_inbound_audio(deps, member_row, envelope.media_id)
    else:
        logger.info(
            "no conversation route for message_type=%s message_id=%s",
            envelope.message_type,
            envelope.message_id,
        )
