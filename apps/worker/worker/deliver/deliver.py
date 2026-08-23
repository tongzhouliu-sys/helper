"""Outbound single entry point (G6 item 1, §5.5 row 1, §6-F1 step 7c):
deliver() is the only place a drafted event ever reaches
communication_event + event_content + message_delivery and goes out over
WhatsApp. It refuses to run without a confirmation_token that verifies
against (draft_id, member_id) — a missing/invalid/expired token is a hard
error, not a silent no-op, since a bug upstream that skips issuing a
token must be loud (§5.5 row 1: "无 token 调用直接抛错并告警").

Translation: U2 (draft generation) already put a `target_text` in the
draft as part of the same structured output, but that is a same-call
preview, not the delivery-grade translation — it can't reflect the
frozen-glossary consistency check (§5.7 row 1/row 2, U7 fallback compare)
that only exists at delivery time. deliver() always re-translates via U3
(`worker.translate.instant`) and sends *that* text; `draft["target_text"]`
is never read here. Frozen-asset exact-match reuse (§5.7 row 1) is
E3-T06's scope, so the glossary passed to U3 is empty for now, and the
within-24h-window free-form send is the only path built here — the
outside-window template path is E3-T07's scope.

Expected draft-store payload (the dict at `draft:{member_id}:{draft_id}`,
written by whatever calls generate_draft()+DraftStore.save() — currently
`worker.orchestrator.delivery.modify_draft()`, and eventually the F1
entrypoint wired in E2-T09): in addition to the existing
raw_inputs/event_type/speaker_role/source_lang/target_lang/draft keys, it
must carry `space_id` and `thread_id` (both str(UUID)) and may carry
`visibility` ("both"/"directed", defaults to "both") — deliver() has no
other source for the conversation's thread grouping.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from prompts import PromptLoader
from prompts.g3 import text_violates_g3
from schemas.enums import Level
from schemas.tokens import ConfirmationToken, TokenError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.channel.port import ChannelPort, DeliveryOutcome, SendResult
from worker.channel.routing import decide_routing, load_channel_prefs
from worker.channel.web import WebPort
from worker.delivery import insert_message_delivery
from worker.llm.client import LLMClient
from worker.state.drafts import DraftStore
from worker.tables import communication_event, employment_episode, event_content, member
from worker.translate.instant import translate_instant
from worker.translate.redline_backtranslate import generate_back_translation

logger = logging.getLogger(__name__)

#: member.role -> the role deliver() looks for as the counterpart. F1/F2
#: are owner<->helper only; agency_contact is a console-only role (P6)
#: and is never a delivery recipient.
_COUNTERPART_ROLE = {"owner": "helper", "helper": "owner"}


class DeliverError(Exception):
    """Base error for deliver() failures."""


class MissingOrInvalidTokenError(DeliverError):
    """No confirmation_token, or it failed verification — deliver() must
    never send without a valid, unexpired, untampered token (G6 item 1)."""


class DraftNotFoundError(DeliverError):
    """The draft this token was issued for is gone from the draft store
    (e.g. past its TTL) by the time deliver() runs."""


class NoActiveRecipientError(DeliverError):
    """No counterpart member/active episode to deliver to (e.g. the
    initiator's role has no defined counterpart, or the episode was
    archived mid-flight) — deliver() has nothing to send to."""


class G3ViolationError(DeliverError):
    """The delivery-grade translation carries G3-forbidden language (a
    person judgement rather than a task instruction). deliver() refuses to
    send and leaves the draft in place so a human can intervene — this is
    the runtime defence line for G3, complementing the offline eval judge
    (bug.md BUG-1)."""


@dataclass(frozen=True)
class DeliverResult:
    event_id: UUID
    delivery_id: UUID | None
    target_text: str
    send_result: SendResult
    #: web-primary recipients defer WhatsApp to the unread escalation
    #: (E7-T10); this flag is that registration hook, and the fields below
    #: carry what the deliver entrypoint needs to register it.
    escalation_pending: bool = False
    recipient_wa_id: str | None = None
    recipient_member_id: str | None = None
    recipient_language: str | None = None
    space_id: str | None = None
    level: str | None = None


async def deliver(
    *,
    draft_id: str,
    member_id: str,
    confirmation_token: str,
    token_secret: str,
    engine: AsyncEngine,
    draft_store: DraftStore,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    outbound: ChannelPort,
    web_port: WebPort | None = None,
) -> DeliverResult:
    if not confirmation_token:
        raise MissingOrInvalidTokenError("deliver() called with no confirmation_token")
    try:
        ConfirmationToken(token_secret).verify(
            confirmation_token, draft_id=draft_id, member_id=member_id
        )
    except TokenError as exc:
        logger.error(
            "deliver() rejected: invalid confirmation_token member_id=%s draft_id=%s: %s",
            member_id,
            draft_id,
            exc,
        )
        raise MissingOrInvalidTokenError(str(exc)) from exc

    payload = await draft_store.get(member_id, draft_id)
    if payload is None or "draft" not in payload:
        raise DraftNotFoundError(
            f"no deliverable draft for member_id={member_id} draft_id={draft_id}"
        )

    draft = payload["draft"]
    space_id = uuid.UUID(payload["space_id"])
    thread_id = uuid.UUID(payload["thread_id"])
    initiator_id = uuid.UUID(member_id)

    async with engine.connect() as conn:
        initiator_row = (
            (await conn.execute(select(member).where(member.c.id == initiator_id)))
            .mappings()
            .first()
        )
        counterpart_role = _COUNTERPART_ROLE.get(initiator_row["role"]) if initiator_row else None
        if initiator_row is None or counterpart_role is None:
            raise NoActiveRecipientError(
                f"member_id={member_id} has no defined delivery counterpart"
            )

        episode_row = (
            (
                await conn.execute(
                    select(employment_episode).where(
                        employment_episode.c.space_id == space_id,
                        employment_episode.c.status == "active",
                    )
                )
            )
            .mappings()
            .first()
        )
        recipient_row = (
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
        if episode_row is None or recipient_row is None:
            raise NoActiveRecipientError(f"no active episode/recipient for space_id={space_id}")

    translation = await translate_instant(
        llm_client,
        prompt_loader,
        source_lang=draft["source_lang"],
        target_lang=draft["target_lang"],
        source_text=draft["source_text"],
        space_id=str(space_id),
    )

    # G3 runtime guard (bug.md BUG-1): refuse to send a translation that
    # carries forbidden person-judgement language. The draft is left intact
    # (not deleted below) so the sender can review and rewrite.
    if text_violates_g3(translation.text):
        logger.error(
            "deliver() blocked: G3 violation in target_text member_id=%s draft_id=%s",
            member_id,
            draft_id,
        )
        raise G3ViolationError("target_text carries G3-forbidden language")

    # Safety-redline content carries a back-translation (01 §U3, 02 §5.7,
    # V1.1 §6.3) so the sender can verify a safety-critical message. Stored
    # under the reserved `back_translation` key of event_content.translations
    # (a non-language convention key, not a language slot) — the receiver's
    # inbox and the sender's timeline both surface this marker.
    translations: dict[str, str] = {draft["target_lang"]: translation.text}
    if draft.get("level") == Level.SAFETY_REDLINE:
        translations["back_translation"] = await generate_back_translation(
            llm_client,
            prompt_loader,
            translated_text=translation.text,
            source_lang=draft["source_lang"],
            target_lang=draft["target_lang"],
            space_id=str(space_id),
        )

    # Routing (V1.1 §2.2): decide per-channel behavior for the recipient.
    # No member_channel rows → WhatsApp only, byte-for-byte the V1.0 path.
    async with engine.connect() as conn:
        channel_prefs = await load_channel_prefs(conn, recipient_row["id"])
    decision = decide_routing(channel_prefs, level=draft.get("level"))

    send_result = (
        await outbound.send_text(recipient_row["wa_id"], translation.text)
        if decision.send_whatsapp and recipient_row["wa_id"] is not None
        else None
    )
    if decision.send_whatsapp and recipient_row["wa_id"] is None:
        logger.info(
            "deliver: skipping WhatsApp send for member_id=%s — wa_id is None (web-only account)",
            recipient_row["id"],
        )
    if decision.publish_web and web_port is None:
        logger.warning(
            "deliver() routed to web for member_id=%s but no web_port wired; "
            "realtime notify skipped",
            recipient_row["id"],
        )

    event_id = uuid.uuid4()
    now = datetime.now(UTC)
    referenced_entries = [uuid.UUID(entry_id) for entry_id in draft.get("referenced_entries", [])]

    whatsapp_delivery_id: UUID | None = None
    web_delivery_id: UUID | None = None
    async with engine.begin() as conn:
        await conn.execute(
            communication_event.insert().values(
                id=event_id,
                space_id=space_id,
                episode_id=episode_row["id"],
                thread_id=thread_id,
                event_type=draft["event_type"],
                initiator_id=initiator_id,
                visibility=payload.get("visibility", "both"),
                level=draft.get("level"),
                related_entries=referenced_entries,
                state="delivered",
                delivered_at=now,
            )
        )
        await conn.execute(
            event_content.insert().values(
                id=uuid.uuid4(),
                event_id=event_id,
                space_id=space_id,
                source_lang=draft["source_lang"],
                source_text=draft["source_text"],
                translations=translations,
                media_refs=[],
                reused_frozen=False,
                created_at=now,
            )
        )
        if send_result is not None:
            whatsapp_delivery_id = await insert_message_delivery(
                conn, space_id=space_id, event_id=event_id, result=send_result
            )
        if decision.publish_web and web_port is not None:
            web_delivery_id = await web_port.record_delivery(
                conn, space_id=space_id, event_id=event_id
            )

    await draft_store.delete(member_id, draft_id)

    if decision.publish_web and web_port is not None:
        await web_port.publish_delivered(member_id=recipient_row["id"], event_id=event_id)

    # DeliverResult keeps a single send_result for callers/logging: the real
    # WhatsApp result when sent, otherwise a synthesized "sent" marking that
    # the event was delivered (recorded + published) over Web.
    primary_result = send_result or SendResult(outcome=DeliveryOutcome.SENT)
    logger.info(
        "delivered event_id=%s space_id=%s member_id=%s whatsapp=%s web=%s outcome=%s",
        event_id,
        space_id,
        member_id,
        decision.send_whatsapp,
        decision.publish_web,
        primary_result.outcome,
    )
    return DeliverResult(
        event_id=event_id,
        delivery_id=whatsapp_delivery_id or web_delivery_id,
        target_text=translation.text,
        send_result=primary_result,
        escalation_pending=decision.register_escalation,
        recipient_wa_id=recipient_row["wa_id"] if decision.register_escalation else None,
        recipient_member_id=str(recipient_row["id"]) if decision.register_escalation else None,
        recipient_language=(
            recipient_row["preferred_language"] if decision.register_escalation else None
        ),
        space_id=str(space_id) if decision.register_escalation else None,
        level=draft.get("level") if decision.register_escalation else None,
    )
