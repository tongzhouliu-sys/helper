"""Outbound TTS audio message acceptance case (DEVELOPMENT_PLAN.md
E3-T02): send_audio() called with raw bytes, and WhatsApp errors mapped
to the same SendResult/DeliveryOutcome contract as text sends.
"""

from unittest.mock import AsyncMock

import pytest
from pywa.errors import WhatsAppError
from worker.channel.audio import send_audio_message
from worker.outbound import DeliveryOutcome


@pytest.fixture
def fake_pywa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_audio.return_value.id = "wamid.audio-1"
    return client


async def test_send_audio_message_uploads_bytes_directly(fake_pywa_client: AsyncMock) -> None:
    result = await send_audio_message(
        fake_pywa_client, "6591234567", b"fake-mp3-bytes", mime_type="audio/mpeg"
    )

    assert result.outcome == DeliveryOutcome.SENT
    assert result.wa_message_id == "wamid.audio-1"
    fake_pywa_client.send_audio.assert_awaited_once_with(
        to="6591234567", audio=b"fake-mp3-bytes", mime_type="audio/mpeg", is_voice=False
    )


async def test_send_audio_message_maps_transient_whatsapp_error(
    fake_pywa_client: AsyncMock,
) -> None:
    fake_pywa_client.send_audio.side_effect = WhatsAppError(
        raw={}, code=1, message="rate limited", is_transient=True
    )

    result = await send_audio_message(
        fake_pywa_client, "6591234567", b"bytes", mime_type="audio/mpeg"
    )

    assert result.outcome == DeliveryOutcome.FAILED_TRANSIENT
    assert result.error_code == 1
