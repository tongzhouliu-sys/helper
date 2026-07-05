"""Fixture-replay tests for the webhook endpoint (DEVELOPMENT_PLAN.md
E1-T07 acceptance criteria): bad signature -> 403, replayed message.id ->
enqueued only once, unknown number -> no session created, and the ACK
response is never blocked by the (mocked) outbound guidance-reply call.
"""

import hashlib
import hmac
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import fakeredis
import pytest
from api.app import create_app
from api.settings import Settings
from fastapi.testclient import TestClient

FIXTURES = Path(__file__).parent / "fixtures"


def _load_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _sign(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


@pytest.fixture(autouse=True)
def _fake_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("api.app.Redis", fakeredis.FakeAsyncRedis)
    # api.app.create_pool builds a *real* arq/redis connection independent
    # of the Redis class patched above; without this, tests would silently
    # enqueue real jobs against whatever Redis happens to be reachable at
    # REDIS_MAIN_URL (e.g. a developer's local docker-compose instance).
    monkeypatch.setattr("api.app.create_pool", AsyncMock(return_value=AsyncMock()))


@pytest.fixture
def known_wa_id() -> str:
    return "6591234567"


@pytest.fixture
def member_lookup(monkeypatch: pytest.MonkeyPatch, known_wa_id: str) -> Iterator[AsyncMock]:
    """Stand-in for the member repository: only `known_wa_id` resolves."""
    member_row = {
        "id": "22222222-2222-2222-2222-222222222222",
        "space_id": "11111111-1111-1111-1111-111111111111",
    }

    async def fake_lookup(_engine: object, wa_id: str) -> dict[str, str] | None:
        return member_row if wa_id == known_wa_id else None

    mock = AsyncMock(side_effect=fake_lookup)
    monkeypatch.setattr("api.channel.router.find_member_by_wa_id", mock)
    yield mock


@pytest.fixture
def client(settings: Settings, member_lookup: AsyncMock) -> Iterator[TestClient]:
    app = create_app(settings=settings)
    with TestClient(app) as test_client:
        yield test_client


def test_get_handshake_succeeds_with_correct_verify_token(
    client: TestClient, settings: Settings
) -> None:
    response = client.get(
        "/webhook/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": settings.meta_verify_token,
            "hub.challenge": "challenge-123",
        },
    )
    assert response.status_code == 200
    assert response.text == "challenge-123"


def test_get_handshake_rejects_wrong_verify_token(client: TestClient) -> None:
    response = client.get(
        "/webhook/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong-token",
            "hub.challenge": "challenge-123",
        },
    )
    assert response.status_code == 403


def test_post_rejects_bad_signature(client: TestClient) -> None:
    body = _load_bytes("text_message.json")
    response = client.post(
        "/webhook/whatsapp",
        content=body,
        headers={"x-hub-signature-256": "sha256=deadbeef"},
    )
    assert response.status_code == 403


def test_post_rejects_missing_signature(client: TestClient) -> None:
    body = _load_bytes("text_message.json")
    response = client.post("/webhook/whatsapp", content=body)
    assert response.status_code == 403


def test_known_number_message_is_enqueued_once(
    client: TestClient, settings: Settings, known_wa_id: str
) -> None:
    body = _load_bytes("text_message.json")
    signature = _sign(body, settings.meta_app_secret)

    response = client.post(
        "/webhook/whatsapp", content=body, headers={"x-hub-signature-256": signature}
    )
    assert response.status_code == 200

    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    entries = client.portal.call(redis.xrange, f"inbox:{known_wa_id}")
    assert len(entries) == 1


def test_duplicate_delivery_is_enqueued_only_once(
    client: TestClient, settings: Settings, known_wa_id: str
) -> None:
    body = _load_bytes("text_message.json")
    signature = _sign(body, settings.meta_app_secret)

    first = client.post(
        "/webhook/whatsapp", content=body, headers={"x-hub-signature-256": signature}
    )
    second = client.post(
        "/webhook/whatsapp", content=body, headers={"x-hub-signature-256": signature}
    )
    assert first.status_code == 200
    assert second.status_code == 200

    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    entries = client.portal.call(redis.xrange, f"inbox:{known_wa_id}")
    assert len(entries) == 1


def test_unknown_number_does_not_create_a_session(
    client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    send_mock = AsyncMock()
    monkeypatch.setattr("api.channel.router.send_text_message", send_mock)

    body = _load_bytes("unknown_number_text_message.json")
    signature = _sign(body, settings.meta_app_secret)

    response = client.post(
        "/webhook/whatsapp", content=body, headers={"x-hub-signature-256": signature}
    )
    assert response.status_code == 200

    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    entries = client.portal.call(redis.xrange, "inbox:6590000000")
    assert entries == []
    send_mock.assert_awaited_once()
    assert send_mock.call_args.kwargs["to_wa_id"] == "6590000000"


def test_ack_returns_200_even_if_guidance_reply_fails(
    client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The guidance reply runs as a background task; a failure in it must
    never turn into a non-2xx ACK to Meta (§4.4/§7.1 no-retry-storm rule)."""
    failing_send = AsyncMock(side_effect=RuntimeError("network is down"))
    monkeypatch.setattr("api.channel.router.send_text_message", failing_send)

    body = _load_bytes("unknown_number_text_message.json")
    signature = _sign(body, settings.meta_app_secret)

    response = client.post(
        "/webhook/whatsapp", content=body, headers={"x-hub-signature-256": signature}
    )
    assert response.status_code == 200


def test_malformed_json_body_is_acked_not_errored(client: TestClient, settings: Settings) -> None:
    body = b"not json at all"
    signature = _sign(body, settings.meta_app_secret)
    response = client.post(
        "/webhook/whatsapp", content=body, headers={"x-hub-signature-256": signature}
    )
    assert response.status_code == 200


def test_downstream_failure_is_dead_lettered_and_still_acked(
    client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("redis is down")

    monkeypatch.setattr("api.channel.router.claim_message_id", boom)

    body = _load_bytes("text_message.json")
    signature = _sign(body, settings.meta_app_secret)
    response = client.post(
        "/webhook/whatsapp", content=body, headers={"x-hub-signature-256": signature}
    )
    assert response.status_code == 200

    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    dead_letters = client.portal.call(redis.lrange, "webhook:deadletter", 0, -1)
    assert len(dead_letters) == 1
    assert json.loads(dead_letters[0])["entry"][0]["id"] == "WABA_ID"


def test_draft_callback_button_bypasses_inbox_stream(
    client: TestClient, settings: Settings, known_wa_id: str
) -> None:
    """A draft-confirmation button (E2-T07) is control flow on an already-
    generated draft, not conversational content: it must never land on the
    inbox:{wa_id} Stream, even though the member is known and the message
    passes idempotency/signature checks like any other."""
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    member_id = "22222222-2222-2222-2222-222222222222"
    client.portal.call(
        redis.set,
        f"state:{member_id}",
        json.dumps({"state": "draft_pending", "draft_id": "draft-1", "confirm_task_id": None}),
    )
    # fakeredis shares one in-memory server across this file's tests (same
    # process, no explicit `server=`), so assert against the stream's
    # length *delta* rather than assuming it starts empty.
    stream_key = f"inbox:{known_wa_id}"
    before = client.portal.call(redis.xlen, stream_key)

    body = _load_bytes("button_reply_cancel.json")
    signature = _sign(body, settings.meta_app_secret)
    response = client.post(
        "/webhook/whatsapp", content=body, headers={"x-hub-signature-256": signature}
    )
    assert response.status_code == 200

    after = client.portal.call(redis.xlen, stream_key)
    assert after == before
    assert client.portal.call(redis.get, f"state:{member_id}") is None


@pytest.mark.parametrize(
    "fixture_name", ["list_reply_confirmation.json", "button_reply_confirm_understood.json"]
)
def test_confirmation_response_bypasses_inbox_stream(
    client: TestClient, settings: Settings, known_wa_id: str, fixture_name: str
) -> None:
    """A U4 option/scenario reply (E3-T04/E3-T05) is control flow on a
    confirmation_task, not conversational content: like draft callbacks,
    it must never land on the inbox:{wa_id} Stream. No confirmation_task
    is seeded here, so the handler raises NoActiveConfirmationTaskError
    (caught, logged) either way — the routing behavior under test doesn't
    depend on that outcome."""
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    stream_key = f"inbox:{known_wa_id}"
    before = client.portal.call(redis.xlen, stream_key)

    body = _load_bytes(fixture_name)
    signature = _sign(body, settings.meta_app_secret)
    response = client.post(
        "/webhook/whatsapp", content=body, headers={"x-hub-signature-256": signature}
    )
    assert response.status_code == 200

    after = client.portal.call(redis.xlen, stream_key)
    assert after == before
