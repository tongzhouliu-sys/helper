"""Text + optional voice delivery acceptance case (DEVELOPMENT_PLAN.md
E3-T02): delivery always produces text; a TTS audio message is added on
top only when the recipient's config allows it (雇员侧默认开启).
"""

from unittest.mock import AsyncMock

import pytest
from worker.channel.voice_delivery import deliver_text_with_optional_voice, should_play_voice
from worker.outbound import OutboundClient


@pytest.fixture
def fake_pywa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_message.return_value.id = "wamid.text-1"
    client.send_audio.return_value.id = "wamid.audio-1"
    return client


@pytest.fixture
def outbound(fake_pywa_client: AsyncMock) -> OutboundClient:
    return OutboundClient(fake_pywa_client)


@pytest.fixture
def fake_provider() -> AsyncMock:
    provider = AsyncMock()
    provider.tts.return_value = b"fake-mp3-bytes"
    return provider


def test_should_play_voice_defaults_on_for_helper_and_off_otherwise() -> None:
    assert should_play_voice("helper") is True
    assert should_play_voice("owner") is False
    assert should_play_voice("agency_contact") is False


def test_should_play_voice_explicit_override_always_wins() -> None:
    assert should_play_voice("helper", tts_enabled=False) is False
    assert should_play_voice("owner", tts_enabled=True) is True


async def test_delivery_produces_text_and_audio_when_voice_enabled(
    fake_pywa_client: AsyncMock, outbound: OutboundClient, fake_provider: AsyncMock
) -> None:
    result = await deliver_text_with_optional_voice(
        outbound=outbound,
        wa_client=fake_pywa_client,
        provider=fake_provider,
        to_wa_id="6591234567",
        text="The kitchen counter still has oil residue",
        language="en",
        member_role="helper",
    )

    assert result.text_result.wa_message_id == "wamid.text-1"
    assert result.audio_result is not None
    assert result.audio_result.wa_message_id == "wamid.audio-1"
    fake_provider.tts.assert_awaited_once_with(
        "The kitchen counter still has oil residue", language="en"
    )
    fake_pywa_client.send_audio.assert_awaited_once_with(
        to="6591234567", audio=b"fake-mp3-bytes", mime_type="audio/mpeg", is_voice=False
    )


async def test_delivery_is_text_only_when_voice_disabled(
    fake_pywa_client: AsyncMock, outbound: OutboundClient, fake_provider: AsyncMock
) -> None:
    result = await deliver_text_with_optional_voice(
        outbound=outbound,
        wa_client=fake_pywa_client,
        provider=fake_provider,
        to_wa_id="6591234567",
        text="厨房台面还有油渍",
        language="zh",
        member_role="helper",
        tts_enabled=False,
    )

    assert result.text_result.wa_message_id == "wamid.text-1"
    assert result.audio_result is None
    fake_provider.tts.assert_not_called()
    fake_pywa_client.send_audio.assert_not_called()


async def test_delivery_is_text_only_for_owner_by_default(
    fake_pywa_client: AsyncMock, outbound: OutboundClient, fake_provider: AsyncMock
) -> None:
    result = await deliver_text_with_optional_voice(
        outbound=outbound,
        wa_client=fake_pywa_client,
        provider=fake_provider,
        to_wa_id="6591234567",
        text="厨房台面还有油渍",
        language="zh",
        member_role="owner",
    )

    assert result.audio_result is None
    fake_provider.tts.assert_not_called()
