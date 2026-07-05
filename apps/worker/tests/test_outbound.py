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


async def test_send_buttons_passes_pywa_button_objects(fake_pywa_client: AsyncMock) -> None:
    fake_pywa_client.send_message.return_value.id = "wamid.buttons-1"
    client = OutboundClient(fake_pywa_client)

    result = await client.send_buttons(
        "6591234567",
        "confirm?",
        [("draft_send", "发送"), ("draft_modify", "修改"), ("draft_cancel", "取消")],
    )

    assert result.outcome is DeliveryOutcome.SENT
    assert result.wa_message_id == "wamid.buttons-1"
    call_kwargs = fake_pywa_client.send_message.call_args.kwargs
    assert call_kwargs["to"] == "6591234567"
    assert call_kwargs["text"] == "confirm?"
    sent_buttons = call_kwargs["buttons"]
    assert [(b.callback_data, b.title) for b in sent_buttons] == [
        ("draft_send", "发送"),
        ("draft_modify", "修改"),
        ("draft_cancel", "取消"),
    ]


async def test_send_buttons_rejects_more_than_three(fake_pywa_client: AsyncMock) -> None:
    client = OutboundClient(fake_pywa_client)
    with pytest.raises(ValueError, match="1-3"):
        await client.send_buttons(
            "6591234567",
            "confirm?",
            [("a", "A"), ("b", "B"), ("c", "C"), ("d", "D")],
        )


async def test_send_buttons_rejects_empty_list(fake_pywa_client: AsyncMock) -> None:
    client = OutboundClient(fake_pywa_client)
    with pytest.raises(ValueError, match="1-3"):
        await client.send_buttons("6591234567", "confirm?", [])


async def test_send_buttons_classifies_errors_same_as_send_text(
    fake_pywa_client: AsyncMock,
) -> None:
    fake_pywa_client.send_message.side_effect = _make_error(is_transient=True)
    client = OutboundClient(fake_pywa_client)

    result = await client.send_buttons("6591234567", "confirm?", [("a", "A")])

    assert result.outcome is DeliveryOutcome.FAILED_TRANSIENT
