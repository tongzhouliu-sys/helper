import pytest
from pydantic import ValidationError
from schemas.drafts import DRAFT_TEXT_MAX_LENGTH, DraftOutput, InboundMessageType, WebhookEnvelope
from schemas.enums import ConfirmStrength, EventType, Level


def _valid_draft(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "draft_id": "d_9f2c",
        "event_type": EventType.ISSUE_REQUEST,
        "source_lang": "zh",
        "target_lang": "id",
        "source_text": "Siti,今天厨房台面还有油渍，请按标准再擦一遍，谢谢。",
        "target_text": "Siti, meja dapur hari ini masih ada noda minyak.",
        "referenced_entries": ["fkb_0132"],
        "level": Level.HARD_STANDARD,
        "confirm_strength": ConfirmStrength.OPTION,
        "tone_flags": [],
        "reused_frozen_translation": False,
    }
    base.update(overrides)
    return base


def test_draft_output_accepts_spec_example() -> None:
    draft = DraftOutput.model_validate(_valid_draft())
    assert draft.draft_id == "d_9f2c"
    assert draft.level is Level.HARD_STANDARD
    assert draft.reused_frozen_translation is False


def test_draft_output_level_is_optional() -> None:
    draft = DraftOutput.model_validate(_valid_draft(level=None))
    assert draft.level is None


def test_draft_output_rejects_oversized_source_text() -> None:
    with pytest.raises(ValidationError):
        DraftOutput.model_validate(_valid_draft(source_text="x" * (DRAFT_TEXT_MAX_LENGTH + 1)))


def test_draft_output_rejects_unknown_event_type() -> None:
    with pytest.raises(ValidationError):
        DraftOutput.model_validate(_valid_draft(event_type="performance_review"))


def test_draft_output_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        DraftOutput.model_validate(_valid_draft(sentiment_score=0.9))


def test_webhook_envelope_round_trip() -> None:
    envelope = WebhookEnvelope.model_validate(
        {
            "message_id": "wamid.HBg==",
            "wa_id": "6591234567",
            "message_type": InboundMessageType.TEXT,
            "received_at": "2026-07-05T08:00:00Z",
            "text": "厨房",
        }
    )
    assert envelope.message_type is InboundMessageType.TEXT
    assert envelope.text == "厨房"
    assert envelope.media_id is None
