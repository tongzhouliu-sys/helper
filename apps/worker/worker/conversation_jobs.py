"""arq entrypoints for the live conversation loop (M5.1). Names match the
job names the api enqueues (`deliver`, `regenerate_draft`) and the
voice-confirm buttons route to (`confirm_transcript`, `discard_transcript`).
Each pulls its dependencies from the worker ctx (populated in
worker.tasks.startup) and drives a pipeline function that already exists
and is tested — this module is only the arq-shaped wiring.
"""

import logging
from typing import Any
from uuid import UUID

from schemas.enums import EventType
from sqlalchemy import select

from worker.deliver.deliver import deliver as _deliver_core
from worker.orchestrator.delivery import modify_draft, send_draft_for_confirmation
from worker.speech.pipeline import (
    confirm_transcript_and_generate_draft,
    discard_pending_transcript,
)
from worker.state.session import DraftConflict
from worker.tables import household_space
from worker.tasks.escalation import load_space_escalation_config, register_unread_escalation

logger = logging.getLogger(__name__)


async def deliver(
    ctx: dict[str, Any], *, draft_id: str, member_id: str, confirmation_token: str
) -> None:
    """G6 send gate → out. Enqueued by the api's "发送" callback (E2-T07)."""
    result = await _deliver_core(
        draft_id=draft_id,
        member_id=member_id,
        confirmation_token=confirmation_token,
        token_secret=ctx["token_secret"],
        engine=ctx["db_engine"],
        draft_store=ctx["draft_store"],
        llm_client=ctx["llm_client"],
        prompt_loader=ctx["prompt_loader"],
        outbound=ctx["outbound"],
        web_port=ctx.get("web_port"),
    )

    # web-primary delivery defers WhatsApp: register the unread escalation
    # (E7-T10), which补达s over WhatsApp T1 if the event stays unread.
    if result.escalation_pending and result.recipient_wa_id and result.space_id:
        space_config = await load_space_escalation_config(ctx["db_engine"], result.space_id)
        await register_unread_escalation(
            ctx["redis"],
            event_id=str(result.event_id),
            member_id=result.recipient_member_id or "",
            wa_id=result.recipient_wa_id,
            language=result.recipient_language or "en",
            text_body=result.target_text,
            space_id=result.space_id,
            level=result.level,
            space_config=space_config,
        )


async def regenerate_draft(
    ctx: dict[str, Any], *, member_id: str, draft_id: str, wa_id: str
) -> None:
    """ "修改" callback: regenerate from the stored draft's inputs and re-send
    with the buttons. The draft stays DRAFT_PENDING throughout."""
    payload = await ctx["draft_store"].get(member_id, draft_id)
    if payload is None:
        logger.info("regenerate for missing draft member_id=%s draft_id=%s", member_id, draft_id)
        return
    result = await modify_draft(
        ctx["llm_client"],
        ctx["prompt_loader"],
        ctx["draft_store"],
        ctx["db_engine"],
        member_id=member_id,
        draft_id=draft_id,
        additional_input="",
        event_type=EventType(payload.get("event_type", "issue_request")),
        speaker_role=payload["speaker_role"],
        source_lang=payload["source_lang"],
        target_lang=payload["target_lang"],
        canonical_language=payload["canonical_language"],
        space_id=UUID(payload["space_id"]),
        thread_id=UUID(payload["thread_id"]),
    )
    await send_draft_for_confirmation(ctx["outbound"], wa_id, result)


async def confirm_transcript(
    ctx: dict[str, Any], *, member_id: str, draft_id: str, wa_id: str
) -> None:
    """Voice "确认" button: the confirmed transcript becomes a draft, which
    then goes DRAFT_PENDING and is sent with the confirm buttons."""
    pending = await ctx["transcript_store"].get(member_id)
    if pending is None:
        logger.info("confirm_transcript with no pending transcript member_id=%s", member_id)
        return
    async with ctx["db_engine"].connect() as conn:
        space = (
            (
                await conn.execute(
                    select(household_space).where(household_space.c.id == UUID(pending["space_id"]))
                )
            )
            .mappings()
            .one()
        )
    result = await confirm_transcript_and_generate_draft(
        transcript_store=ctx["transcript_store"],
        draft_store=ctx["draft_store"],
        llm_client=ctx["llm_client"],
        prompt_loader=ctx["prompt_loader"],
        context_engine=ctx["db_engine"],
        member_id=member_id,
        draft_id=draft_id,
        event_type=EventType.ISSUE_REQUEST,
        canonical_language=space["canonical_language"],
    )
    if result.success and result.draft is not None:
        try:
            await ctx["session"].begin_draft(member_id, draft_id)
        except DraftConflict:
            logger.info("voice draft conflict for member_id=%s", member_id)
    await send_draft_for_confirmation(ctx["outbound"], wa_id, result)


async def discard_transcript(ctx: dict[str, Any], *, member_id: str) -> None:
    """Voice "重新录制" button: drop the pending transcript."""
    await discard_pending_transcript(ctx["transcript_store"], member_id)
