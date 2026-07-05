import pytest
from pydantic import ValidationError
from schemas.enums import (
    ConfirmStrength,
    EventType,
    FkbEntrySource,
    FkbEntryStatus,
    FkbLayer,
    Level,
    Visibility,
)
from schemas.events import ConfirmationTaskPayload, EventPayload, FkbEntryPayload


def test_event_payload_defaults_to_both_visibility() -> None:
    event = EventPayload.model_validate(
        {
            "space_id": "space-1",
            "episode_id": "episode-1",
            "thread_id": "thread-1",
            "event_type": EventType.RECOGNITION,
            "initiator_id": "member-1",
        }
    )
    assert event.visibility is Visibility.BOTH
    assert event.level is None
    assert event.related_entries == []


def test_event_payload_rejects_unknown_visibility() -> None:
    with pytest.raises(ValidationError):
        EventPayload.model_validate(
            {
                "space_id": "space-1",
                "episode_id": "episode-1",
                "thread_id": "thread-1",
                "event_type": EventType.RECOGNITION,
                "initiator_id": "member-1",
                "visibility": "private",
            }
        )


def test_fkb_entry_payload_defaults_to_proposed_status() -> None:
    entry = FkbEntryPayload.model_validate(
        {
            "space_id": "space-1",
            "layer": FkbLayer.L2_STANDARD,
            "level": Level.HARD_STANDARD,
            "canonical_text": "厨房台面每日擦拭一次",
            "reason": "防止油渍堆积影响租约验收",
            "source": FkbEntrySource.DOCUMENT_IMPORT,
        }
    )
    assert entry.status is FkbEntryStatus.PROPOSED
    assert entry.parent_id is None


def test_confirmation_task_payload_requires_strength_and_member() -> None:
    task = ConfirmationTaskPayload.model_validate(
        {
            "member_id": "member-2",
            "strength": ConfirmStrength.SCENARIO,
            "payload": {"options": ["A", "B"]},
            "related_entry_id": "entry-1",
        }
    )
    assert task.strength is ConfirmStrength.SCENARIO
    assert task.related_event_id is None

    with pytest.raises(ValidationError):
        ConfirmationTaskPayload.model_validate({"strength": ConfirmStrength.SCENARIO})
