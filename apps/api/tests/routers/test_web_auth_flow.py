"""Web auth end-to-end (DEVELOPMENT_PLAN.md E7-T04): both login methods
(OTP + magic link) establish a cookie session; refresh rotates and a
replayed old refresh is rejected; logout-all revokes every session; login
is rate-limited and CSRF is enforced on state-changing calls. Needs a real
migrated Postgres (auth_session) + fakeredis; skips if Postgres unreachable.
"""

from api.auth.cookies import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME
from api.auth.csrf import CSRF_COOKIE_NAME
from api.auth.magic_link import issue_magic_link
from fastapi.testclient import TestClient


def _login_via_otp(client: TestClient, wa_id: str) -> str:
    client.post("/auth/otp", json={"wa_id": wa_id})
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    code = client.portal.call(redis.get, f"console_otp:{wa_id}").decode()
    resp = client.post("/auth/verify", json={"wa_id": wa_id, "code": code})
    assert resp.status_code == 200
    access_token: str = resp.json()["access_token"]
    return access_token


def test_otp_login_sets_web_session_cookies_and_keeps_bearer(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    bearer = _login_via_otp(client, str(seeded_owner["owner_wa_id"]))
    assert ACCESS_COOKIE_NAME in client.cookies
    assert REFRESH_COOKIE_NAME in client.cookies
    assert CSRF_COOKIE_NAME in client.cookies
    # the returned token still works as a console bearer (E4-T01 compat).
    assert client.get("/space", headers={"Authorization": f"Bearer {bearer}"}).status_code == 200


def test_magic_link_request_enqueues_send_job(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    resp = client.post("/auth/magic-link", json={"wa_id": seeded_owner["owner_wa_id"]})
    assert resp.status_code == 200
    client.app.state.arq_pool.enqueue_job.assert_awaited()  # type: ignore[attr-defined]


def test_magic_link_login_is_one_time(client: TestClient, seeded_owner: dict[str, object]) -> None:
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    token = client.portal.call(issue_magic_link, redis, str(seeded_owner["owner_wa_id"]))

    resp = client.post("/auth/magic-link/consume", json={"token": token})
    assert resp.status_code == 200
    assert ACCESS_COOKIE_NAME in resp.cookies

    replay = client.post("/auth/magic-link/consume", json={"token": token})
    assert replay.status_code == 401


def test_refresh_rotates_and_replayed_old_refresh_is_rejected(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    _login_via_otp(client, str(seeded_owner["owner_wa_id"]))
    old_refresh = client.cookies[REFRESH_COOKIE_NAME]

    refreshed = client.post(
        "/auth/session/refresh", headers={"X-CSRF-Token": client.cookies[CSRF_COOKIE_NAME]}
    )
    assert refreshed.status_code == 200
    assert client.cookies[REFRESH_COOKIE_NAME] != old_refresh

    # Replay the pre-rotation refresh token: its row was revoked → 401.
    client.cookies.set(REFRESH_COOKIE_NAME, old_refresh, path="/auth")
    replay = client.post(
        "/auth/session/refresh", headers={"X-CSRF-Token": client.cookies[CSRF_COOKIE_NAME]}
    )
    assert replay.status_code == 401


def test_refresh_without_csrf_header_is_forbidden(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    _login_via_otp(client, str(seeded_owner["owner_wa_id"]))
    resp = client.post("/auth/session/refresh")
    assert resp.status_code == 403


def test_logout_all_revokes_access_and_refresh(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    bearer = _login_via_otp(client, str(seeded_owner["owner_wa_id"]))
    old_refresh = client.cookies[REFRESH_COOKIE_NAME]
    assert client.get("/space", headers={"Authorization": f"Bearer {bearer}"}).status_code == 200

    resp = client.post(
        "/auth/logout-all", headers={"X-CSRF-Token": client.cookies[CSRF_COOKIE_NAME]}
    )
    assert resp.status_code == 200

    # access token was evicted immediately (全设备吊销).
    assert client.get("/space", headers={"Authorization": f"Bearer {bearer}"}).status_code == 401
    # and the refresh row is revoked, so it can't mint a new session either.
    client.cookies.set(REFRESH_COOKIE_NAME, old_refresh, path="/auth")
    client.cookies.set(CSRF_COOKIE_NAME, "csrf-probe", path="/")
    replay = client.post("/auth/session/refresh", headers={"X-CSRF-Token": "csrf-probe"})
    assert replay.status_code == 401


def test_otp_requests_are_rate_limited(client: TestClient, seeded_owner: dict[str, object]) -> None:
    wa_id = str(seeded_owner["owner_wa_id"])
    statuses = [client.post("/auth/otp", json={"wa_id": wa_id}).status_code for _ in range(6)]
    assert statuses[:5] == [200, 200, 200, 200, 200]
    assert statuses[5] == 429
