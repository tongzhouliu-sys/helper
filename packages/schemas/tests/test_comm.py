"""Web-channel comm payload contracts (V1.1 §4/§5): validation rules and
the closed-enum guarantee on the realtime wire message."""

import pytest
from pydantic import ValidationError
from schemas.comm import (
    DraftCreateRequest,
    LoginStartRequest,
    PushSubscriptionRequest,
    RealtimeMessage,
    TaskRespondRequest,
    TranscriptConfirmRequest,
)
from schemas.drafts import DRAFT_TEXT_MAX_LENGTH
from schemas.enums import LoginTokenType, RealtimeEventType


def test_draft_create_accepts_text_only() -> None:
    req = DraftCreateRequest(text="厨房台面要每天擦")
    assert req.text is not None
    assert req.media_ref is None


def test_draft_create_accepts_media_ref_only() -> None:
    req = DraftCreateRequest(media_ref="oss://voice/abc.webm")
    assert req.media_ref == "oss://voice/abc.webm"
    assert req.text is None


def test_draft_create_rejects_both_sources() -> None:
    with pytest.raises(ValidationError):
        DraftCreateRequest(text="hi", media_ref="oss://voice/abc.webm")


def test_draft_create_rejects_neither_source() -> None:
    with pytest.raises(ValidationError):
        DraftCreateRequest()


def test_draft_create_enforces_800_char_cap() -> None:
    """P15: the 800-char cap applies at the Web entry too."""
    with pytest.raises(ValidationError):
        DraftCreateRequest(text="x" * (DRAFT_TEXT_MAX_LENGTH + 1))


def test_payloads_forbid_extra_fields() -> None:
    with pytest.raises(ValidationError):
        TranscriptConfirmRequest(text="ok", surprise="nope")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        TaskRespondRequest(response_id="confirm_understood", extra=1)  # type: ignore[call-arg]


def test_login_start_defaults_to_otp() -> None:
    assert LoginStartRequest(wa_id="6591234567").method is LoginTokenType.OTP
    assert (
        LoginStartRequest(wa_id="6591234567", method=LoginTokenType.MAGIC_LINK).method
        is LoginTokenType.MAGIC_LINK
    )


def test_push_subscription_requires_keys() -> None:
    req = PushSubscriptionRequest(
        endpoint="https://push.example/abc",
        keys={"p256dh": "k", "auth": "a"},
    )
    assert req.keys.p256dh == "k"
    with pytest.raises(ValidationError):
        PushSubscriptionRequest(endpoint="https://push.example/abc")  # type: ignore[call-arg]


def test_realtime_message_accepts_whitelisted_type() -> None:
    msg = RealtimeMessage(
        type=RealtimeEventType.EVENT_DELIVERED,
        ref_id="evt-1",
        ts="2026-07-05T00:00:00Z",  # type: ignore[arg-type]
    )
    assert msg.type is RealtimeEventType.EVENT_DELIVERED


def test_realtime_message_rejects_unlisted_type() -> None:
    """V1.1 §2.3: publishing a type outside the closed enum is rejected at
    the contract layer — no wire type can slip past the schema."""
    with pytest.raises(ValidationError):
        RealtimeMessage(
            type="operational.reminder",  # type: ignore[arg-type]
            ref_id="evt-1",
            ts="2026-07-05T00:00:00Z",  # type: ignore[arg-type]
        )
