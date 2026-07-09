"""WhatsApp webhook: GET verify-token handshake, POST message intake (§4.1,
§4.4, §7.1).

POST flow: signature check -> idempotency claim -> member routing lookup
-> enqueue to inbox:{wa_id} Stream -> 200. Every step up to enqueue is a
fast local Redis/Postgres call, matching the documented ACK path (§4.4);
the one genuinely slow, external call in this module (the unknown-number
guidance reply, over the network to Meta) is scheduled as a background
task so it never delays the ACK. Any failure after signature verification
is caught, logged to a dead-letter list, and still answered with 200 —
Meta retries aggressively on non-2xx, so a transient local failure must
never look like a signature/auth problem to the caller (§7.1).

Draft-confirmation button replies (send/modify/cancel, §5.5 item 1) are
the one envelope type that never reaches that Stream: they're a
control-flow action on an already-generated draft, not conversational
content for the U1-U7 pipeline, so they're routed to callback.py's fast
path instead (E2-T07).
"""

import json
import logging
import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import PlainTextResponse, Response
from schemas.drafts import InboundMessageType

from api.channel.callback import DRAFT_CALLBACK_IDS, NoActiveDraftError, handle_draft_callback
from api.channel.confirmation_callback import (
    CONFIRMATION_OPTION_CALLBACK_IDS,
    NoActiveConfirmationTaskError,
    handle_confirmation_response,
)
from api.channel.idempotency import claim_message_id
from api.channel.members import find_member_by_wa_id
from api.channel.outbound import send_text_message
from api.channel.parsing import extract_envelopes
from api.channel.security import SIGNATURE_HEADER, verify_signature
from api.logging import trace_id_var
from api.state.drafts import DraftStore
from api.state.session import SessionStateMachine

logger = logging.getLogger(__name__)

router = APIRouter()

UNKNOWN_NUMBER_GUIDANCE = (
    "Hi! This WhatsApp number isn't linked to a household yet. "
    "Please ask your household owner to add you, or contact support."
)

INBOX_STREAM_PREFIX = "inbox:"
DEAD_LETTER_KEY = "webhook:deadletter"

#: Voice transcript-confirm button ids (mirror worker.speech.pipeline).
_CALLBACK_VOICE_CONFIRM = "voice_confirm"
_CALLBACK_VOICE_RERECORD = "voice_rerecord"
_VOICE_CALLBACK_IDS = frozenset({_CALLBACK_VOICE_CONFIRM, _CALLBACK_VOICE_RERECORD})


@router.get("/webhook/whatsapp")
async def verify_webhook(request: Request) -> Response:
    settings = request.app.state.settings
    if not settings.meta_verify_token:
        return PlainTextResponse("whatsapp not configured", status_code=503)
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and challenge and token == settings.meta_verify_token:
        return PlainTextResponse(challenge, status_code=200)
    return PlainTextResponse("forbidden", status_code=403)


@router.post("/webhook/whatsapp")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks) -> Response:
    settings = request.app.state.settings
    if not settings.meta_app_secret:
        return PlainTextResponse("whatsapp not configured", status_code=503)
    body = await request.body()
    signature = request.headers.get(SIGNATURE_HEADER)

    if not verify_signature(body, signature, settings.meta_app_secret):
        return PlainTextResponse("forbidden", status_code=403)

    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        logger.warning("dropping webhook body that is not valid JSON")
        return PlainTextResponse("ok", status_code=200)

    try:
        await _process_payload(request, payload, background_tasks)
    except Exception:
        logger.exception("webhook processing failed; routing to dead-letter")
        await request.app.state.redis_main.rpush(DEAD_LETTER_KEY, json.dumps(payload))

    return PlainTextResponse("ok", status_code=200)


async def _process_payload(
    request: Request, payload: dict[str, Any], background_tasks: BackgroundTasks
) -> None:
    settings = request.app.state.settings
    redis_main = request.app.state.redis_main
    redis_draft = request.app.state.redis_draft
    db_engine = request.app.state.db_engine
    arq_pool = request.app.state.arq_pool

    for envelope in extract_envelopes(payload):
        is_new = await claim_message_id(redis_main, envelope.message_id)
        if not is_new:
            logger.info("duplicate message_id=%s, dropping replay", envelope.message_id)
            continue

        member_row = await find_member_by_wa_id(db_engine, envelope.wa_id)
        if member_row is None:
            logger.info("unknown wa_id=%s, discarding and replying with guidance", envelope.wa_id)
            background_tasks.add_task(
                send_text_message,
                access_token=settings.meta_access_token,
                phone_number_id=settings.meta_phone_number_id,
                to_wa_id=envelope.wa_id,
                body=UNKNOWN_NUMBER_GUIDANCE,
            )
            continue

        if (
            envelope.message_type is InboundMessageType.BUTTON_REPLY
            and envelope.button_id in DRAFT_CALLBACK_IDS
        ):
            try:
                await handle_draft_callback(
                    callback_id=envelope.button_id,
                    member_id=str(member_row["id"]),
                    space_id=member_row["space_id"],
                    wa_id=envelope.wa_id,
                    draft_store=DraftStore(redis_draft),
                    session=SessionStateMachine(redis_main),
                    db_engine=db_engine,
                    arq_pool=arq_pool,
                    token_secret=settings.confirmation_token_secret,
                )
            except NoActiveDraftError:
                logger.info(
                    "draft callback with no active draft: wa_id=%s button_id=%s",
                    envelope.wa_id,
                    envelope.button_id,
                )
            continue

        # Voice transcript confirm/re-record (§5.6, M5.1): control flow on a
        # pending transcript, routed to the worker's confirm/discard entry
        # points rather than the inbox Stream. Job names + button ids mirror
        # worker.speech.pipeline / worker.conversation_jobs (duplicated across
        # the boundary, same as every other api→worker handoff).
        if (
            envelope.message_type is InboundMessageType.BUTTON_REPLY
            and envelope.button_id in _VOICE_CALLBACK_IDS
        ):
            if envelope.button_id == _CALLBACK_VOICE_CONFIRM:
                await arq_pool.enqueue_job(
                    "confirm_transcript",
                    member_id=str(member_row["id"]),
                    draft_id=str(uuid.uuid4()),
                    wa_id=envelope.wa_id,
                )
            else:
                await arq_pool.enqueue_job("discard_transcript", member_id=str(member_row["id"]))
            continue

        # U4 option/scenario replies (E3-T04/E3-T05): control flow on a
        # confirmation_task, not conversational content, so — like draft
        # callbacks above — it never reaches the inbox Stream. List
        # replies are used *only* for scenario-strength confirmations
        # anywhere in this system, so any list_reply is routed here.
        confirmation_response_id = (
            envelope.button_id
            if (
                envelope.message_type is InboundMessageType.BUTTON_REPLY
                and envelope.button_id in CONFIRMATION_OPTION_CALLBACK_IDS
            )
            else envelope.list_id
            if envelope.message_type is InboundMessageType.LIST_REPLY
            else None
        )
        if confirmation_response_id is not None:
            try:
                await handle_confirmation_response(
                    member_id=str(member_row["id"]),
                    response_id=confirmation_response_id,
                    db_engine=db_engine,
                )
            except NoActiveConfirmationTaskError:
                logger.info(
                    "confirmation response with no pending task: wa_id=%s response_id=%s",
                    envelope.wa_id,
                    confirmation_response_id,
                )
            continue

        # Stamp the request trace_id so the worker + deliver stages join the
        # same trace as this ACK (§9 webhook->worker->deliver).
        traced = envelope.model_copy(update={"trace_id": trace_id_var.get()})
        await redis_main.xadd(
            f"{INBOX_STREAM_PREFIX}{traced.wa_id}",
            {"envelope": traced.model_dump_json()},
        )
