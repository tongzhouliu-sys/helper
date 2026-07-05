from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from schemas.drafts import InboundMessageType, WebhookEnvelope
from worker.handlers.echo import echo_handler


def _envelope_fields(envelope: WebhookEnvelope) -> dict[bytes, bytes]:
    return {b"envelope": envelope.model_dump_json().encode()}


@pytest.fixture(autouse=True)
def _worker_env(monkeypatch: pytest.MonkeyPatch, worker_settings_env: dict[str, str]) -> None:
    for key, value in worker_settings_env.items():
        monkeypatch.setenv(key, value)
    from worker.settings import get_settings

    get_settings.cache_clear()


async def test_echo_handler_sends_back_the_same_text() -> None:
    envelope = WebhookEnvelope(
        message_id="wamid.1",
        wa_id="6591234567",
        message_type=InboundMessageType.TEXT,
        received_at=datetime.now(UTC),
        text="厨房",
    )

    fake_client = AsyncMock()
    fake_client.send_message.return_value.id = "wamid.echo-1"

    with patch("worker.handlers.echo.WhatsApp", return_value=fake_client):
        await echo_handler(_envelope_fields(envelope))

    fake_client.send_message.assert_awaited_once_with(to="6591234567", text="厨房")


async def test_echo_handler_skips_non_text_messages() -> None:
    envelope = WebhookEnvelope(
        message_id="wamid.2",
        wa_id="6591234567",
        message_type=InboundMessageType.AUDIO,
        received_at=datetime.now(UTC),
        media_id="MEDIA1",
    )

    fake_client = AsyncMock()
    with patch("worker.handlers.echo.WhatsApp", return_value=fake_client):
        await echo_handler(_envelope_fields(envelope))

    fake_client.send_message.assert_not_awaited()


async def test_echo_handler_skips_text_message_with_empty_body() -> None:
    envelope = WebhookEnvelope(
        message_id="wamid.3",
        wa_id="6591234567",
        message_type=InboundMessageType.TEXT,
        received_at=datetime.now(UTC),
        text=None,
    )

    fake_client = AsyncMock()
    with patch("worker.handlers.echo.WhatsApp", return_value=fake_client):
        await echo_handler(_envelope_fields(envelope))

    fake_client.send_message.assert_not_awaited()
