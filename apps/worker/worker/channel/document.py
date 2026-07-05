"""Outbound document message (§4.3 "document 消息送达双方"): pywa's
send_document() accepts raw bytes and uploads them itself. Mirrors
worker.channel.audio's send/error-classification shape so a failed
document send is reported through the same SendResult/DeliveryOutcome
contract message_delivery already understands.
"""

from pywa.errors import WhatsAppError
from pywa_async import WhatsApp

from worker.outbound import DeliveryOutcome, SendResult


async def send_document_message(
    client: WhatsApp,
    to_wa_id: str,
    document_bytes: bytes,
    *,
    filename: str,
    caption: str | None = None,
) -> SendResult:
    try:
        sent = await client.send_document(
            to=to_wa_id, document=document_bytes, filename=filename, caption=caption
        )
    except WhatsAppError as exc:
        if exc.is_transient is True:
            outcome = DeliveryOutcome.FAILED_TRANSIENT
        elif exc.is_transient is False:
            outcome = DeliveryOutcome.FAILED_PERMANENT
        else:
            outcome = DeliveryOutcome.FAILED_UNKNOWN
        return SendResult(outcome=outcome, error_code=exc.code, error_message=exc.message)

    return SendResult(outcome=DeliveryOutcome.SENT, wa_message_id=sent.id)
