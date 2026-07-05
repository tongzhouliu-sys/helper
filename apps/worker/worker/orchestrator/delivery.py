"""Draft delivery and the modify loop (§6-F1 steps 5-7b, §4.3).

Sends the confirmed-draft-so-far back to whoever is drafting it, as free
text plus the three reply buttons the channel supports (§4.3: "上限3个，
恰好占满"). "Modify" collects more raw input, merges it with whatever's
already in the draft store, and re-runs generation (E2-T05); the
DRAFT_PENDING conflict prompt (E2-T03) is sent through the same
button-message mechanism.
"""

from typing import Any
from uuid import UUID

from prompts import PromptLoader
from schemas.enums import EventType
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.llm.client import LLMClient
from worker.orchestrator.context import assemble_context
from worker.orchestrator.draft import DraftGenerationResult, generate_draft
from worker.outbound import OutboundClient, SendResult
from worker.state.drafts import DraftStore
from worker.state.session import build_draft_conflict_prompt

#: (callback_data, title) — order matters: it's the order WhatsApp renders
#: the three reply buttons in.
DRAFT_CONFIRM_BUTTONS: list[tuple[str, str]] = [
    ("draft_send", "发送"),
    ("draft_modify", "修改"),
    ("draft_cancel", "取消"),
]


async def send_draft_for_confirmation(
    outbound: OutboundClient, wa_id: str, draft_result: DraftGenerationResult
) -> SendResult:
    """Sends the draft (confirmation is always over the sender's own-
    language text, per product doc §2.2 rule 3) or, if generation
    degraded, the manual-input prompt instead — either way as free text
    plus the send/modify/cancel buttons.
    """
    if draft_result.success and draft_result.draft is not None:
        text = draft_result.draft.source_text
    else:
        text = draft_result.fallback_text or ""
    return await outbound.send_buttons(wa_id, text, DRAFT_CONFIRM_BUTTONS)


async def send_draft_conflict_prompt(
    outbound: OutboundClient, wa_id: str, existing_draft_id: str
) -> SendResult:
    prompt = build_draft_conflict_prompt(existing_draft_id)
    text = "您有一份待确认的草稿，要补充到当前草稿，还是另起新事项？"
    buttons = [(button["id"], button["title"]) for button in prompt["buttons"]]
    return await outbound.send_buttons(wa_id, text, buttons)


async def modify_draft(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    draft_store: DraftStore,
    context_engine: AsyncEngine,
    *,
    member_id: str,
    draft_id: str,
    additional_input: str,
    event_type: EventType,
    speaker_role: str,
    source_lang: str,
    target_lang: str,
    canonical_language: str,
    space_id: UUID,
    thread_id: UUID,
) -> DraftGenerationResult:
    """Collects the new input, merges it with whatever's already been said
    for this draft, and regenerates — the "补充到当前草稿" flow, and also
    what a plain "修改" button press drives.
    """
    existing = await draft_store.get(member_id, draft_id)
    raw_inputs: list[str] = (existing or {}).get("raw_inputs", [])
    raw_inputs = [*raw_inputs, additional_input]
    merged_source_text = " ".join(raw_inputs)

    context = await assemble_context(
        context_engine,
        llm_client,
        prompt_loader,
        space_id=space_id,
        thread_id=thread_id,
        speaker_role=speaker_role,
        source_lang=source_lang,
        source_text=merged_source_text,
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
        source_text=merged_source_text,
        target_lang=target_lang,
        space_id=str(space_id),
    )

    payload: dict[str, Any] = {
        "raw_inputs": raw_inputs,
        "event_type": event_type.value,
        "speaker_role": speaker_role,
        "source_lang": source_lang,
        "target_lang": target_lang,
    }
    if result.success and result.draft is not None:
        payload["draft"] = result.draft.model_dump(mode="json")
    await draft_store.save(member_id, draft_id, payload)

    return result
