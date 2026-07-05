"""G1/G3 governance assertion: no model in this package carries a scoring,
attitude, personality, or supervisory field. This is a release-gate test,
not a style preference (DEVELOPMENT_PLAN.md governance rules apply to
every task).
"""

import re

from schemas.comm import (
    DraftCreateRequest,
    DraftPatchRequest,
    LoginStartRequest,
    OtpVerifyRequest,
    PushSubscriptionKeys,
    PushSubscriptionRequest,
    ReadReceiptRequest,
    RealtimeMessage,
    TaskConfirmRequest,
    TaskRespondRequest,
    TranscriptConfirmRequest,
)
from schemas.drafts import DraftOutput, WebhookEnvelope
from schemas.events import ConfirmationTaskPayload, EventPayload, FkbEntryPayload
from schemas.tokens import ConfirmationTokenClaims

ALL_MODELS = [
    DraftOutput,
    WebhookEnvelope,
    EventPayload,
    FkbEntryPayload,
    ConfirmationTaskPayload,
    # Web channel extension (V1.1 §4/§5/§6.4) — same G1/G3 field-set gate.
    DraftCreateRequest,
    TranscriptConfirmRequest,
    DraftPatchRequest,
    TaskConfirmRequest,
    TaskRespondRequest,
    ReadReceiptRequest,
    PushSubscriptionKeys,
    PushSubscriptionRequest,
    LoginStartRequest,
    OtpVerifyRequest,
    RealtimeMessage,
]

# G3: attitude/personality/scoring vocabulary. G1: supervisory vocabulary
# (geo/score/fine/duration-as-worked-hours), per E6-T03's own keyword set.
FORBIDDEN_FIELD_NAME_PATTERN = re.compile(
    r"(score|rating|grade|rank|attitude|mood|sentiment|personality|character_trait|"
    r"emotion|punish|fine_amount|geo|gps|location|clock_in|clock_out|duration|work_hours)",
    re.IGNORECASE,
)


def test_pydantic_models_have_no_forbidden_fields() -> None:
    offenders = []
    for model in ALL_MODELS:
        for field_name in model.model_fields:
            if FORBIDDEN_FIELD_NAME_PATTERN.search(field_name):
                offenders.append(f"{model.__name__}.{field_name}")
    assert offenders == []


def test_confirmation_token_claims_have_no_forbidden_fields() -> None:
    offenders = [
        field_name
        for field_name in ConfirmationTokenClaims.__dataclass_fields__
        if FORBIDDEN_FIELD_NAME_PATTERN.search(field_name)
    ]
    assert offenders == []


def test_tone_flags_is_the_only_suggestion_style_field_and_is_not_an_attitude_label() -> None:
    """tone_flags (§5.4) is a sender-only UX hint, not a persisted attitude tag.

    This package defines no persistence path for DraftOutput at all, so the
    "must never be persisted" rule (§5.4/§5.5 item 2) holds structurally;
    this test just pins down that the field exists and is a plain string list,
    not a scored/enumerated evaluation of the sender or helper.
    """
    field = DraftOutput.model_fields["tone_flags"]
    assert field.annotation == list[str]
