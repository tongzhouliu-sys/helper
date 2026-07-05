"""F2 delivery wrapper (§6-F2): deliver() (E2-T08) stays the one and only
place drafted content reaches communication_event/event_content/
message_delivery and goes out — this adds nothing to that gate. It only
attaches the optional cultural annotation (worker.orchestrator.annotation)
as a follow-up plain-text message when the initiator is the helper, so F1
(owner -> helper) and F2 (helper -> owner) share the exact same send gate
with no second path for the confirmed content itself.

The pre-delivery peek at the draft store (rather than a field on
DeliverResult) is because deliver() already deletes the draft once it
finishes (G4); the source text/languages needed for the annotation must
be read before that call, not after.
"""

from uuid import UUID

from prompts import PromptLoader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.deliver.deliver import DeliverResult, deliver
from worker.llm.client import LLMClient
from worker.orchestrator.annotation import generate_cultural_annotation
from worker.outbound import OutboundClient
from worker.state.drafts import DraftStore
from worker.tables import member

#: F2 is specifically the helper -> owner direction; F1 (owner-initiated)
#: never gets an annotation.
_ANNOTATION_ELIGIBLE_INITIATOR_ROLE = "helper"
_ANNOTATION_RECIPIENT_ROLE = "owner"


async def deliver_with_optional_annotation(
    *,
    draft_id: str,
    member_id: str,
    confirmation_token: str,
    token_secret: str,
    engine: AsyncEngine,
    draft_store: DraftStore,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
) -> DeliverResult:
    pending = await draft_store.get(member_id, draft_id)

    result = await deliver(
        draft_id=draft_id,
        member_id=member_id,
        confirmation_token=confirmation_token,
        token_secret=token_secret,
        engine=engine,
        draft_store=draft_store,
        llm_client=llm_client,
        prompt_loader=prompt_loader,
        outbound=outbound,
    )

    if pending is None:
        return result  # deliver() itself would already have raised on this

    async with engine.connect() as conn:
        initiator_row = (
            (await conn.execute(select(member).where(member.c.id == UUID(member_id))))
            .mappings()
            .first()
        )
    if initiator_row is None or initiator_row["role"] != _ANNOTATION_ELIGIBLE_INITIATOR_ROLE:
        return result

    draft = pending["draft"]
    space_id = UUID(pending["space_id"])
    async with engine.connect() as conn:
        recipient_row = (
            (
                await conn.execute(
                    select(member).where(
                        member.c.space_id == space_id,
                        member.c.role == _ANNOTATION_RECIPIENT_ROLE,
                        member.c.status == "active",
                    )
                )
            )
            .mappings()
            .first()
        )
    if recipient_row is None:
        return result

    annotation = await generate_cultural_annotation(
        llm_client,
        prompt_loader,
        source_lang=draft["source_lang"],
        target_lang=draft["target_lang"],
        source_text=draft["source_text"],
        space_id=str(space_id),
    )
    if annotation:
        await outbound.send_text(recipient_row["wa_id"], annotation)

    return result
