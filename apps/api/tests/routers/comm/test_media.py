"""Media presign (DEVELOPMENT_PLAN.md E7-T07): short-TTL upload references,
and expired/tampered references refused."""

import time

import pytest
from api.routers.comm.media import MAX_TTL_SECONDS, MediaPresigner, MediaRefError
from fastapi.testclient import TestClient


def test_issue_then_verify_round_trips() -> None:
    p = MediaPresigner("secret")
    key, ref, expires_at = p.issue(kind="voice", member_id="m1")
    claims = p.verify(ref)
    assert claims.key == key
    assert claims.kind == "voice"
    assert claims.member_id == "m1"
    assert claims.expires_at == expires_at


def test_ttl_is_capped_at_ten_minutes() -> None:
    p = MediaPresigner("secret")
    _, _, expires_at = p.issue(kind="voice", member_id="m1", now=1000)
    assert expires_at - 1000 <= MAX_TTL_SECONDS
    with pytest.raises(ValueError):
        p.issue(kind="voice", member_id="m1", ttl_seconds=MAX_TTL_SECONDS + 1)


def test_expired_ref_is_rejected() -> None:
    p = MediaPresigner("secret")
    _, ref, expires_at = p.issue(kind="voice", member_id="m1", now=1000)
    with pytest.raises(MediaRefError):
        p.verify(ref, now=expires_at + 1)


def test_tampered_ref_is_rejected() -> None:
    p = MediaPresigner("secret")
    _, ref, _ = p.issue(kind="voice", member_id="m1")
    with pytest.raises(MediaRefError):
        p.verify(ref[:-2] + ("00" if not ref.endswith("00") else "11"))


def test_ref_from_a_different_secret_is_rejected() -> None:
    _, ref, _ = MediaPresigner("secret-a").issue(kind="voice", member_id="m1")
    with pytest.raises(MediaRefError):
        MediaPresigner("secret-b").verify(ref)


def test_voice_upload_url_requires_web_session(client: TestClient) -> None:
    assert client.post("/media/voice-upload-url").status_code == 401


def _login(client: TestClient, wa_id: str) -> None:
    client.post("/auth/otp", json={"wa_id": wa_id})
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    code = client.portal.call(redis.get, f"console_otp:{wa_id}").decode()
    assert client.post("/auth/verify", json={"wa_id": wa_id, "code": code}).status_code == 200


def test_voice_upload_url_returns_presigned_target(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    _login(client, str(seeded_owner["owner_wa_id"]))
    resp = client.post("/media/voice-upload-url")
    assert resp.status_code == 200
    body = resp.json()
    assert body["media_ref"]
    assert body["key"].startswith("drafts/")
    assert body["key"].endswith(".webm")
    assert 0 < body["expires_at"] - int(time.time()) <= MAX_TTL_SECONDS
    # the returned ref verifies under the app's presign secret.
    secret = client.app.state.settings.confirmation_token_secret  # type: ignore[attr-defined]
    assert MediaPresigner(secret).verify(body["media_ref"]).kind == "voice"
