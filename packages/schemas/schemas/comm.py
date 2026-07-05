"""Web-channel communication API payload contracts (V1.1 §4, §5, §6.4).

Request DTOs for the `apps/api/routers/comm/` surface (E7-T07 ~ E7-T11):
draft creation / transcript confirmation / draft patch, confirmation-task
response, read receipt, Web Push subscription, and one-time login. Like the
rest of packages/schemas these are transport DTOs only — no persistence, no
scoring/attitude fields (G1/G3, enforced by test_no_forbidden_fields.py).

The Web draft entry reuses the same 800-char cap as WhatsApp (P15,
DRAFT_TEXT_MAX_LENGTH), so a confirmed draft always fits a template variable.
"""

from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from schemas.drafts import DRAFT_TEXT_MAX_LENGTH
from schemas.enums import EventType, Level, LoginTokenType, RealtimeEventType


class DraftCreateRequest(BaseModel):
    """POST /comm/drafts (V1.1 §4): start a draft from typed text or an
    uploaded voice `media_ref` — exactly one of the two. Voice goes through
    ASR asynchronously and the transcript returns over SSE as
    `draft.transcript_ready`. `event_type` is the workbench's three-equal
    entry choice (§6.2); when omitted the pipeline default applies.
    """

    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=DRAFT_TEXT_MAX_LENGTH)
    media_ref: str | None = None
    event_type: EventType | None = None

    @model_validator(mode="after")
    def _exactly_one_source(self) -> Self:
        if (self.text is None) == (self.media_ref is None):
            raise ValueError("exactly one of text / media_ref must be provided")
        return self


class TranscriptConfirmRequest(BaseModel):
    """POST /comm/drafts/{id}/transcript-confirm (V1.1 §4, §6.3): the sender
    confirms — and may have edited — their own-language transcript before it
    enters generation (the "confirm the transcript before translating" rule,
    §5.6).
    """

    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=DRAFT_TEXT_MAX_LENGTH)


class DraftPatchRequest(BaseModel):
    """PATCH /comm/drafts/{id} (V1.1 §4): append supplementary input and
    regenerate — the "修改" flow, reusing the E2-T03/E2-T05 draft pipeline.
    """

    model_config = ConfigDict(extra="forbid")

    additional_input: str = Field(max_length=DRAFT_TEXT_MAX_LENGTH)


class TaskConfirmRequest(BaseModel):
    """POST /comm/drafts/{id}/confirm (V1.1 §4, G6): the Web side's single
    confirmation entry. The server issues a ConfirmationToken and enqueues
    deliver — symmetric with the WhatsApp send button, same gate. The draft
    id is in the path; the workbench's editable event_type/level land here as
    final overrides when the sender changed them (§6.2).
    """

    model_config = ConfigDict(extra="forbid")

    event_type: EventType | None = None
    level: Level | None = None


class TaskRespondRequest(BaseModel):
    """POST /comm/tasks/{id}/respond (V1.1 §4, §2.4): a confirmation-task
    reply. `response_id` is the chosen option/scenario button id — the same
    field the WhatsApp callback records (`response={"response_id": ...}`), so
    both channels answer through one idempotent path.
    """

    model_config = ConfigDict(extra="forbid")

    response_id: str


class ReadReceiptRequest(BaseModel):
    """POST /comm/events/{id}/read (V1.1 §4, §2.4): the Web read receipt. The
    event id is in the path and the server stamps `read_at`; this body pins
    the contract (extra fields forbidden) so no scoring/timing field can ride
    along (G1) — reading an event cancels the pending unread-escalation task.
    """

    model_config = ConfigDict(extra="forbid")


class PushSubscriptionKeys(BaseModel):
    """The `keys` object of a browser PushManager subscription (VAPID)."""

    model_config = ConfigDict(extra="forbid")

    p256dh: str
    auth: str


class PushSubscriptionRequest(BaseModel):
    """POST /push/subscriptions (V1.1 §4, §6.4): register a browser Web Push
    subscription. Mirrors the PushManager subscription JSON (endpoint + keys);
    `ua` is optional client metadata. 410-gone endpoints are cleaned up
    server-side (E7-T11).
    """

    model_config = ConfigDict(extra="forbid")

    endpoint: str
    keys: PushSubscriptionKeys
    ua: str | None = None


class LoginStartRequest(BaseModel):
    """POST /auth/otp | /auth/magic-link (V1.1 §5): request a one-time Web
    login credential delivered over WhatsApp. `method` selects OTP (phone +
    code) or a magic link (one-tap). Rate-limited and one-time (E7-T04).
    """

    model_config = ConfigDict(extra="forbid")

    wa_id: str
    method: LoginTokenType = LoginTokenType.OTP


class OtpVerifyRequest(BaseModel):
    """POST /auth/verify (V1.1 §5): consume a WhatsApp-delivered OTP for the
    given number. A magic link is consumed via its URL token instead (no body).
    """

    model_config = ConfigDict(extra="forbid")

    wa_id: str
    code: str


class RealtimeMessage(BaseModel):
    """Wire shape published to `rt:{member_id}` and forwarded over SSE
    (V1.1 §2.3): `{type, ref_id, ts}`. `type` is the closed RealtimeEventType
    enum — publishing outside it is rejected (E7-T05); `ref_id` points at the
    event/draft/task/summary the client should refetch.
    """

    model_config = ConfigDict(extra="forbid")

    type: RealtimeEventType
    ref_id: str
    ts: datetime
