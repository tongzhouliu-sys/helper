from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from schemas.drafts import InboundMessageType, WebhookEnvelope
from worker.handlers.dispatch import make_dispatch_handler
from worker.settings import Settings


def _fields(envelope: WebhookEnvelope) -> dict[bytes, bytes]:
    return {b"envelope": envelope.model_dump_json().encode()}


@pytest.fixture
def settings(worker_settings_env: dict[str, str]) -> Settings:
    return Settings(_env_file=None, **worker_settings_env)  # type: ignore[call-arg]


async def test_invited_member_gets_bound_not_routed(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    envelope = WebhookEnvelope(
        message_id="wamid.1",
        wa_id="6591234567",
        message_type=InboundMessageType.TEXT,
        received_at=datetime.now(UTC),
        text="hello",
    )
    member_row = {
        "id": "member-1",
        "space_id": "space-1",
        "wa_id": "6591234567",
        "status": "invited",
    }

    monkeypatch.setattr(
        "worker.handlers.dispatch.find_member_by_wa_id", AsyncMock(return_value=member_row)
    )
    bind_mock = AsyncMock()
    monkeypatch.setattr("worker.handlers.dispatch.bind_member_and_record_consent", bind_mock)
    route_mock = AsyncMock()
    monkeypatch.setattr("worker.handlers.dispatch.route_envelope", route_mock)

    handler = make_dispatch_handler(object(), object(), settings, object())  # type: ignore[arg-type]
    await handler(_fields(envelope))

    bind_mock.assert_awaited_once()
    assert bind_mock.await_args.args[2] == member_row
    assert bind_mock.await_args.args[3] == settings.consent_message_text
    route_mock.assert_not_awaited()


async def test_active_member_is_routed_to_pipeline_not_bound(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    envelope = WebhookEnvelope(
        message_id="wamid.2",
        wa_id="6591234567",
        message_type=InboundMessageType.TEXT,
        received_at=datetime.now(UTC),
        text="hello again",
    )
    member_row = {
        "id": "member-1",
        "space_id": "space-1",
        "wa_id": "6591234567",
        "status": "active",
    }

    monkeypatch.setattr(
        "worker.handlers.dispatch.find_member_by_wa_id", AsyncMock(return_value=member_row)
    )
    bind_mock = AsyncMock()
    monkeypatch.setattr("worker.handlers.dispatch.bind_member_and_record_consent", bind_mock)
    route_mock = AsyncMock()
    monkeypatch.setattr("worker.handlers.dispatch.route_envelope", route_mock)

    handler = make_dispatch_handler(object(), object(), settings, object())  # type: ignore[arg-type]
    await handler(_fields(envelope))

    route_mock.assert_awaited_once()
    # routed with (conversation, member_row, envelope)
    assert route_mock.await_args.args[1] == member_row
    bind_mock.assert_not_awaited()


async def test_unknown_member_row_is_dropped_without_error(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    envelope = WebhookEnvelope(
        message_id="wamid.3",
        wa_id="6590000000",
        message_type=InboundMessageType.TEXT,
        received_at=datetime.now(UTC),
        text="hello",
    )
    monkeypatch.setattr(
        "worker.handlers.dispatch.find_member_by_wa_id", AsyncMock(return_value=None)
    )
    bind_mock = AsyncMock()
    monkeypatch.setattr("worker.handlers.dispatch.bind_member_and_record_consent", bind_mock)
    route_mock = AsyncMock()
    monkeypatch.setattr("worker.handlers.dispatch.route_envelope", route_mock)

    handler = make_dispatch_handler(object(), object(), settings, object())  # type: ignore[arg-type]
    await handler(_fields(envelope))  # should not raise

    bind_mock.assert_not_awaited()
    route_mock.assert_not_awaited()
