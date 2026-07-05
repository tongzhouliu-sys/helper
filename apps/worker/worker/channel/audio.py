"""Outbound TTS audio message (§4.3: "语音播报 | TTS 产出 → 上传媒体 → 出站
audio"). pywa's send_audio() accepts raw bytes directly and uploads them
itself — no separate upload_media() call needed here.

Mirrors worker.outbound.OutboundClient's own send/error-classification
shape (that module isn't in this task's directory) so a failed TTS send
is reported through the exact same SendResult/DeliveryOutcome contract
message_delivery already understands.
"""

from pywa.errors import WhatsAppError
from pywa_async import WhatsApp

from worker.outbound import DeliveryOutcome, SendResult


async def send_audio_message(
    client: WhatsApp, to_wa_id: str, audio_bytes: bytes, *, mime_type: str
) -> SendResult:
    try:
        sent = await client.send_audio(
            to=to_wa_id, audio=audio_bytes, mime_type=mime_type, is_voice=False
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
