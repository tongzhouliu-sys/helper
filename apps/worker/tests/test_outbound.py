from unittest.mock import AsyncMock

import pytest
from pywa.errors import WhatsAppError
from worker.outbound import DeliveryOutcome, OutboundClient


def _make_error(
    *, is_transient: bool | None, code: int = 4, message: str = "boom"
) -> WhatsAppError:
    return WhatsAppError(raw={}, code=code, message=message, is_transient=is_transient)


@pytest.fixture
def fake_pywa_client() -> AsyncMock:
    return AsyncMock()


async def test_send_text_returns_sent_result_with_message_id(fake_pywa_client: AsyncMock) -> None:
    fake_pywa_client.send_message.return_value.id = "wamid.abc123"
    client = OutboundClient(fake_pywa_client)

    result = await client.send_text("6591234567", "hello")

    assert result.outcome is DeliveryOutcome.SENT
    assert result.wa_message_id == "wamid.abc123"
    assert result.db_status == "sent"
    fake_pywa_client.send_message.assert_awaited_once_with(to="6591234567", text="hello")


async def test_send_text_classifies_transient_error(fake_pywa_client: AsyncMock) -> None:
    fake_pywa_client.send_message.side_effect = _make_error(is_transient=True)
    client = OutboundClient(fake_pywa_client)

    result = await client.send_text("6591234567", "hello")

    assert result.outcome is DeliveryOutcome.FAILED_TRANSIENT
    assert result.db_status == "failed"
    assert result.wa_message_id is None


async def test_send_text_classifies_permanent_error(fake_pywa_client: AsyncMock) -> None:
    fake_pywa_client.send_message.side_effect = _make_error(is_transient=False)
    client = OutboundClient(fake_pywa_client)

    result = await client.send_text("6591234567", "hello")

    assert result.outcome is DeliveryOutcome.FAILED_PERMANENT
    assert result.db_status == "failed"


async def test_send_text_classifies_unknown_transience_as_unknown(
    fake_pywa_client: AsyncMock,
) -> None:
    fake_pywa_client.send_message.side_effect = _make_error(is_transient=None)
    client = OutboundClient(fake_pywa_client)

    result = await client.send_text("6591234567", "hello")

    assert result.outcome is DeliveryOutcome.FAILED_UNKNOWN
    assert result.db_status == "failed"


async def test_send_text_preserves_error_code_and_message(fake_pywa_client: AsyncMock) -> None:
    fake_pywa_client.send_message.side_effect = _make_error(
        is_transient=True, code=131056, message="Too many requests"
    )
    client = OutboundClient(fake_pywa_client)

    result = await client.send_text("6591234567", "hello")

    assert result.error_code == 131056
    assert result.error_message == "Too many requests"
