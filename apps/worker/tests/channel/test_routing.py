"""Delivery routing matrix (DEVELOPMENT_PLAN.md E7-T06): preference × online
× level → per-channel decision (V1.1 §2.2)."""

from datetime import UTC, datetime, timedelta

from schemas.enums import Channel, ChannelPreference, Level
from worker.channel.routing import ChannelPref, decide_routing, is_online


def _pref(channel: Channel, preference: ChannelPreference, last_seen: datetime | None = None):
    return ChannelPref(channel=channel, preference=preference, last_seen_at=last_seen)


def test_no_channel_config_falls_back_to_whatsapp_only() -> None:
    d = decide_routing([])
    assert (d.send_whatsapp, d.publish_web, d.register_escalation) == (True, False, False)
    assert d.skipped == ()


def test_helper_default_whatsapp_primary_web_off() -> None:
    d = decide_routing(
        [
            _pref(Channel.WHATSAPP, ChannelPreference.PRIMARY),
            _pref(Channel.WEB, ChannelPreference.OFF),
        ]
    )
    assert d.send_whatsapp is True
    assert d.publish_web is False
    assert d.register_escalation is False
    assert d.skipped == (Channel.WEB,)


def test_owner_dual_channel_whatsapp_primary_web_secondary() -> None:
    d = decide_routing(
        [
            _pref(Channel.WHATSAPP, ChannelPreference.PRIMARY),
            _pref(Channel.WEB, ChannelPreference.SECONDARY),
        ]
    )
    # WhatsApp sent as V1.0; Web kept in sync; no escalation needed.
    assert (d.send_whatsapp, d.publish_web, d.register_escalation) == (True, True, False)


def test_web_primary_defers_whatsapp_and_registers_escalation() -> None:
    d = decide_routing(
        [
            _pref(Channel.WEB, ChannelPreference.PRIMARY),
            _pref(Channel.WHATSAPP, ChannelPreference.SECONDARY),
        ]
    )
    assert d.send_whatsapp is False
    assert d.publish_web is True
    assert d.register_escalation is True


def test_web_primary_with_whatsapp_off_has_no_escalation() -> None:
    d = decide_routing(
        [
            _pref(Channel.WEB, ChannelPreference.PRIMARY),
            _pref(Channel.WHATSAPP, ChannelPreference.OFF),
        ]
    )
    assert (d.send_whatsapp, d.publish_web, d.register_escalation) == (False, True, False)
    assert d.skipped == (Channel.WHATSAPP,)


def test_both_off_sends_nowhere_and_records_both_skipped() -> None:
    d = decide_routing(
        [
            _pref(Channel.WHATSAPP, ChannelPreference.OFF),
            _pref(Channel.WEB, ChannelPreference.OFF),
        ]
    )
    assert (d.send_whatsapp, d.publish_web) == (False, False)
    assert set(d.skipped) == {Channel.WHATSAPP, Channel.WEB}


def test_online_dimension_is_reported_from_web_last_seen() -> None:
    now = datetime(2026, 7, 5, 12, 0, tzinfo=UTC)
    fresh = decide_routing(
        [_pref(Channel.WEB, ChannelPreference.PRIMARY, now - timedelta(minutes=1))], now=now
    )
    stale = decide_routing(
        [_pref(Channel.WEB, ChannelPreference.PRIMARY, now - timedelta(hours=1))], now=now
    )
    assert fresh.web_online is True
    assert stale.web_online is False
    # online state doesn't change the send/publish decision at this layer.
    assert fresh.publish_web is stale.publish_web is True


def test_level_is_passed_through_for_escalation_timing() -> None:
    d = decide_routing([_pref(Channel.WEB, ChannelPreference.PRIMARY)], level=Level.SAFETY_REDLINE)
    assert d.level is Level.SAFETY_REDLINE


def test_is_online_none_last_seen_is_offline() -> None:
    assert is_online(None) is False
