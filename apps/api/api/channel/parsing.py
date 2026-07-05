"""Raw Meta webhook JSON -> WebhookEnvelope (§4.4).

Only `value.messages` entries become envelopes. `value.statuses` (delivery/
read receipts for our own outbound sends) arrive on the same webhook but
aren't inbound messages; recording them is message_delivery bookkeeping,
wired up once that table has a writer (E1-T08+). Unknown message `type`
values are skipped rather than raising, since Meta adds types over time
and one unsupported message in a batch shouldn't drop the rest.
"""

import contextlib
from datetime import UTC, datetime
from typing import Any

from schemas.drafts import InboundMessageType, WebhookEnvelope

_TYPE_MAP = {
    "text": InboundMessageType.TEXT,
    "audio": InboundMessageType.AUDIO,
    "image": InboundMessageType.IMAGE,
}


def _parse_message(raw: dict[str, Any]) -> WebhookEnvelope | None:
    message_id = raw.get("id")
    wa_id = raw.get("from")
    if not message_id or not wa_id:
        return None

    raw_type = raw.get("type")
    received_at = datetime.now(UTC)
    if timestamp := raw.get("timestamp"):
        with contextlib.suppress(ValueError, OSError):
            received_at = datetime.fromtimestamp(int(timestamp), tz=UTC)

    if raw_type in _TYPE_MAP:
        envelope_kwargs: dict[str, Any] = {}
        if raw_type == "text":
            envelope_kwargs["text"] = raw.get("text", {}).get("body")
        else:
            envelope_kwargs["media_id"] = raw.get(raw_type, {}).get("id")
        return WebhookEnvelope(
            message_id=message_id,
            wa_id=wa_id,
            message_type=_TYPE_MAP[raw_type],
            received_at=received_at,
            **envelope_kwargs,
        )

    if raw_type == "interactive":
        interactive = raw.get("interactive", {})
        interactive_type = interactive.get("type")
        if interactive_type == "button_reply":
            return WebhookEnvelope(
                message_id=message_id,
                wa_id=wa_id,
                message_type=InboundMessageType.BUTTON_REPLY,
                received_at=received_at,
                button_id=interactive.get("button_reply", {}).get("id"),
            )
        if interactive_type == "list_reply":
            return WebhookEnvelope(
                message_id=message_id,
                wa_id=wa_id,
                message_type=InboundMessageType.LIST_REPLY,
                received_at=received_at,
                list_id=interactive.get("list_reply", {}).get("id"),
            )

    return None


def extract_envelopes(payload: dict[str, Any]) -> list[WebhookEnvelope]:
    envelopes: list[WebhookEnvelope] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for raw_message in value.get("messages", []):
                if envelope := _parse_message(raw_message):
                    envelopes.append(envelope)
    return envelopes
