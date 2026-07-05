"""GET /comm/stream auth gate (DEVELOPMENT_PLAN.md E7-T05): the SSE endpoint
is cookie-authenticated, so an unauthenticated request is 401 — a member can
only ever reach their own channel (no cross-member subscription)."""

from fastapi.testclient import TestClient


def test_stream_requires_web_session(client: TestClient) -> None:
    resp = client.get("/comm/stream")
    assert resp.status_code == 401
