"""pywa-backed outbound WhatsApp client (§5.6 Provider-style abstraction):
callers depend on OutboundClient, never on pywa directly, so the SDK can
be swapped without touching business code.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum

from pywa.errors import WhatsAppError
from pywa.types import Button, SentMessage
from pywa_async import WhatsApp


class DeliveryOutcome(StrEnum):
    SENT = "sent"
    FAILED_TRANSIENT = "failed_transient"
    FAILED_PERMANENT = "failed_permanent"
    FAILED_UNKNOWN = "failed_unknown"


#: message_delivery.status only allows sent/delivered/read/failed (§3.3);
#: the transient/permanent/unknown distinction is for the caller's own
#: retry decision and isn't persisted.
_DB_STATUS = {
    DeliveryOutcome.SENT: "sent",
    DeliveryOutcome.FAILED_TRANSIENT: "failed",
    DeliveryOutcome.FAILED_PERMANENT: "failed",
    DeliveryOutcome.FAILED_UNKNOWN: "failed",
}

#: WhatsApp's interactive reply buttons cap out at 3 (§4.3).
MAX_REPLY_BUTTONS = 3


@dataclass(frozen=True)
class SendResult:
    outcome: DeliveryOutcome
    wa_message_id: str | None = None
    error_code: int | None = None
    error_message: str | None = None

    @property
    def db_status(self) -> str:
        return _DB_STATUS[self.outcome]


class OutboundClient:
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
