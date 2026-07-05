from schemas.enums import (
    Channel,
    ChannelPreference,
    ConfirmStrength,
    ConsensusState,
    EventState,
    EventType,
    Level,
    LoginTokenType,
    MemberStatus,
    OutboundType,
    RealtimeEventType,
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


# --- Web channel extension (V1.1 §2.1/§2.2/§2.3/§5) ---------------------


def test_channel_values() -> None:
    assert {member.value for member in Channel} == {"whatsapp", "web"}


def test_channel_preference_values() -> None:
    assert {member.value for member in ChannelPreference} == {
        "primary",
        "secondary",
        "off",
    }


def test_realtime_event_type_is_closed_whitelist() -> None:
    """V1.1 §2.3: the SSE / Web Push event set is a closed enum, isomorphic
    with the G6 active-messaging whitelist. This pins the exact set so a new
    wire type cannot be published without editing the schema (and this test).
    """
    assert {member.value for member in RealtimeEventType} == {
        "event.delivered",
        "draft.updated",
        "draft.transcript_ready",
        "task.created",
        "task.resolved",
        "summary.ready",
    }
    assert len(RealtimeEventType) == 6


def test_login_token_type_values() -> None:
    assert {member.value for member in LoginTokenType} == {"otp", "magic_link"}
