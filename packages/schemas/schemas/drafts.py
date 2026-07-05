"""U2 draft output contract and inbound webhook envelope (§4.4, §5.4)."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from schemas.enums import ConfirmStrength, EventType, Level

# 4.2: template variable length is ~1024 chars; the generation-side cap on
# draft body length is set below that so a confirmed draft always fits.
DRAFT_TEXT_MAX_LENGTH = 800


class DraftOutput(BaseModel):
    """Structured U2 output (§5.4). No score/attitude/personality field exists
    here or anywhere in this package — enforced by test_no_forbidden_fields.py.
    `tone_flags` is a suggestion-only hint echoed back to the sender; it must
    never be persisted (§5.4, §5.5 item 2) — packages/schemas defines no
    persistence path, so that guarantee holds structurally.
    """

    model_config = ConfigDict(extra="forbid")

    draft_id: str
    event_type: EventType
    source_lang: str
    target_lang: str
    source_text: str = Field(max_length=DRAFT_TEXT_MAX_LENGTH)
    target_text: str
    referenced_entries: list[str] = Field(default_factory=list)
    level: Level | None = None
    confirm_strength: ConfirmStrength
    tone_flags: list[str] = Field(default_factory=list)
    reused_frozen_translation: bool = False


class InboundMessageType(StrEnum):
    TEXT = "text"
    AUDIO = "audio"
    IMAGE = "image"
    BUTTON_REPLY = "button_reply"
    LIST_REPLY = "list_reply"


class WebhookEnvelope(BaseModel):
    """Normalized inbound message written to `inbox:{wa_id}` after signature
    verification and idempotency dedup (§4.4). The channel adapter maps raw
    Meta webhook payloads into this shape before enqueueing.
    """

    model_config = ConfigDict(extra="forbid")

    message_id: str
    wa_id: str
    message_type: InboundMessageType
    received_at: datetime
    text: str | None = None
    media_id: str | None = None
    button_id: str | None = None
    list_id: str | None = None
    #: Propagated from the api webhook request (§9): carried through the
    #: inbox Stream so worker + deliver logs join the same trace as the
    #: original ACK. Optional so older enqueued envelopes still parse.
    trace_id: str | None = None
