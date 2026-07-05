"""M0 smoke-test handler (acceptance: "测试号发文本收到echo"). Doesn't touch
communication_event/message_delivery — there's no real event behind a
smoke-test round trip; record_delivery() is exercised directly by its own
tests instead.
"""

import logging

from pywa_async import WhatsApp
from schemas.drafts import InboundMessageType, WebhookEnvelope

from worker.outbound import OutboundClient
from worker.settings import get_settings

logger = logging.getLogger(__name__)


async def echo_handler(fields: dict[bytes, bytes]) -> None:
    envelope = WebhookEnvelope.model_validate_json(fields[b"envelope"])
    if envelope.message_type is not InboundMessageType.TEXT or not envelope.text:
        logger.info("skipping echo for non-text message_id=%s", envelope.message_id)
        return

    settings = get_settings()
    client = WhatsApp(phone_id=settings.meta_phone_number_id, token=settings.meta_access_token)
    outbound = OutboundClient(client)
    result = await outbound.send_text(envelope.wa_id, envelope.text)
    logger.info("echo to %s: %s", envelope.wa_id, result.outcome)
