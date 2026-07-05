"""Routes each dequeued envelope to first-contact binding or normal
handling (§4.5). The api-side gateway (E1-T07) already dropped anything
from a wa_id with no member row at all; this is the finer-grained check,
made when the worker actually consumes the message, for a member row that
exists but hasn't completed first-contact binding yet.
"""

import logging

from schemas.drafts import WebhookEnvelope
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.handlers.binding import bind_member_and_record_consent, is_first_contact
from worker.handlers.conversation import ConversationDeps, route_envelope
from worker.members import find_member_by_wa_id
from worker.observability.tracing import use_trace_id
from worker.outbound import OutboundClient
from worker.settings import Settings
from worker.stream_consumer import EnvelopeHandler

logger = logging.getLogger(__name__)


def make_dispatch_handler(
    engine: AsyncEngine,
    outbound: OutboundClient,
    settings: Settings,
    conversation: ConversationDeps,
) -> EnvelopeHandler:
    async def handle(fields: dict[bytes, bytes]) -> None:
        envelope = WebhookEnvelope.model_validate_json(fields[b"envelope"])
        # Bind the api-stamped trace_id so every log line for this message
        # (through deliver) joins the same trace as the webhook ACK (§9).
        with use_trace_id(envelope.trace_id):
            member_row = await find_member_by_wa_id(engine, envelope.wa_id)
            if member_row is None:
                # Shouldn't happen: the api gateway only enqueues known wa_ids.
                # Logged rather than raised so one bad entry doesn't wedge the
                # consumer loop (§4.4/§7.1 failure-isolation posture).
                logger.warning("no member found for enqueued wa_id=%s; dropping", envelope.wa_id)
                return

            if is_first_contact(member_row):
                await bind_member_and_record_consent(
                    engine, outbound, member_row, settings.consent_message_text
                )
                return

            # Bound member: route inbound content into the orchestration
            # pipeline (M5.1 — was echo-only before).
            await route_envelope(conversation, member_row, envelope)

    return handle
