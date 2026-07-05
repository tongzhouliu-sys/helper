"""WhatsApp implementation of ChannelPort (V1.1 §2.1): the pywa-backed
outbound client migrated here as-is from worker.outbound.OutboundClient
(E1-T08). Callers depend on ChannelPort / WhatsAppPort, never on pywa
directly, so a second channel (WebPort, E7-T06) can be added without
touching business code.

Behaviour is unchanged from the original OutboundClient: send_text /
send_buttons carry over verbatim, send_task is the ChannelPort name for the
interactive reply-button send, and send_audio / send_document reuse the same
_send error-classification the standalone worker.channel.audio /
worker.channel.document helpers apply — same SendResult / DeliveryOutcome
contract, same pywa call shape.
"""

from collections.abc import Awaitable, Callable

from pywa.errors import WhatsAppError
from pywa.types import Button, SentMessage
from pywa_async import WhatsApp

from worker.channel.port import (
    MAX_REPLY_BUTTONS,
    ChannelPort,
    DeliveryOutcome,
    SendResult,
)


class WhatsAppPort(ChannelPort):
    def __init__(self, client: WhatsApp) -> None:
        self._client = client

    async def send_text(self, to_wa_id: str, text: str) -> SendResult:
        return await self._send(lambda: self._client.send_message(to=to_wa_id, text=text))

    async def send_buttons(
        self, to_wa_id: str, text: str, buttons: list[tuple[str, str]]
    ) -> SendResult:
        """buttons: (callback_data, title) pairs, at most MAX_REPLY_BUTTONS."""
        if not 1 <= len(buttons) <= MAX_REPLY_BUTTONS:
            raise ValueError(f"buttons must have 1-{MAX_REPLY_BUTTONS} entries, got {len(buttons)}")

        pywa_buttons = [Button(title=title, callback_data=data) for data, title in buttons]
        return await self._send(
            lambda: self._client.send_message(to=to_wa_id, text=text, buttons=pywa_buttons)
        )

    async def send_task(
        self, to_wa_id: str, text: str, buttons: list[tuple[str, str]]
    ) -> SendResult:
        """ChannelPort.send_task over WhatsApp is an interactive reply-button
        message (§4.3): the draft send/modify/cancel prompt and the option-
        strength confirmation task both take this shape."""
        return await self.send_buttons(to_wa_id, text, buttons)

    async def send_audio(self, to_wa_id: str, audio_bytes: bytes, *, mime_type: str) -> SendResult:
        return await self._send(
            lambda: self._client.send_audio(
                to=to_wa_id, audio=audio_bytes, mime_type=mime_type, is_voice=False
            )
        )

    async def send_document(
        self,
        to_wa_id: str,
        document_bytes: bytes,
        *,
        filename: str,
        caption: str | None = None,
    ) -> SendResult:
        return await self._send(
            lambda: self._client.send_document(
                to=to_wa_id, document=document_bytes, filename=filename, caption=caption
            )
        )

    async def _send(self, send_call: Callable[[], Awaitable[SentMessage]]) -> SendResult:
        try:
            sent = await send_call()
        except WhatsAppError as exc:
            if exc.is_transient is True:
                outcome = DeliveryOutcome.FAILED_TRANSIENT
            elif exc.is_transient is False:
                outcome = DeliveryOutcome.FAILED_PERMANENT
            else:
                outcome = DeliveryOutcome.FAILED_UNKNOWN
            return SendResult(outcome=outcome, error_code=exc.code, error_message=exc.message)

        return SendResult(outcome=DeliveryOutcome.SENT, wa_message_id=sent.id)
