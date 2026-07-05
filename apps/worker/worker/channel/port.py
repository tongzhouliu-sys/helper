"""Channel abstraction (V1.1 §2.1, P11): outbound sending is expressed
through the ChannelPort interface so the deliver() gate (G6 item 1) and
each send call site depend on the abstraction rather than on a concrete
SDK. WhatsAppPort (worker.channel.whatsapp) is the only implementation
today; WebPort joins it in E7-T06 together with the delivery router.

This module also owns the shared outbound value types (DeliveryOutcome /
SendResult / MAX_REPLY_BUTTONS) that previously lived in worker.outbound;
worker.outbound now re-exports them so existing imports keep working.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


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


class ChannelPort(Protocol):
    """The outbound send surface every channel implements (V1.1 §2.1).

    Recipients are addressed by their channel handle (the WhatsApp wa_id
    today); every send reports through the same SendResult contract that
    message_delivery already understands. The deliver() gate and the F1/F2
    send call sites depend on this Protocol, never on pywa directly.
    """

    async def send_text(self, to_wa_id: str, text: str) -> SendResult: ...

    async def send_task(
        self, to_wa_id: str, text: str, buttons: list[tuple[str, str]]
    ) -> SendResult: ...

    async def send_audio(
        self, to_wa_id: str, audio_bytes: bytes, *, mime_type: str
    ) -> SendResult: ...

    async def send_document(
        self,
        to_wa_id: str,
        document_bytes: bytes,
        *,
        filename: str,
        caption: str | None = None,
    ) -> SendResult: ...
