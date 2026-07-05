from schemas.enums import (
    ConfirmStrength,
    ConsensusState,
    EventState,
    EventType,
    Level,
    MemberStatus,
    OutboundType,
    SessionState,
    Visibility,
)


def test_event_type_values() -> None:
    assert {member.value for member in EventType} == {
        "issue_request",
        "recognition",
        "clarification",
        "system",
    }


def test_visibility_values() -> None:
    assert {member.value for member in Visibility} == {"both", "directed"}


def test_level_values() -> None:
    assert {member.value for member in Level} == {
        "safety_redline",
        "hard_standard",
        "preference",
    }


def test_event_state_values() -> None:
    assert {member.value for member in EventState} == {
        "delivered",
        "responded",
        "understood",
        "closed",
    }


def test_consensus_state_values() -> None:
    assert {member.value for member in ConsensusState} == {
        "uninformed",
        "informed",
        "understood",
        "deviation",
        "revising",
    }


def test_confirm_strength_values() -> None:
    assert {member.value for member in ConfirmStrength} == {
        "read_receipt",
        "option",
        "scenario",
        "readback",
    }


def test_outbound_type_is_t0_to_t4_whitelist() -> None:
    assert [member.value for member in OutboundType] == [
        "consent_onboarding",
        "msg_delivery",
        "confirm_request",
        "summary_notice",
        "sediment_proposal",
    ]
    assert len(OutboundType) == 5


def test_member_status_values() -> None:
    assert {member.value for member in MemberStatus} == {"invited", "active"}


def test_session_state_values() -> None:
    assert {member.value for member in SessionState} == {
        "idle",
        "draft_pending",
        "confirm_pending",
    }
