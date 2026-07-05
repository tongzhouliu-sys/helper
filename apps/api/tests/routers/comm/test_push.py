"""Web Push subscription endpoints (DEVELOPMENT_PLAN.md E7-T11): register /
revoke, auth + CSRF gates. Needs Postgres + fakeredis."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text


def _login(client: TestClient, wa_id: str) -> None:
    client.post("/auth/otp", json={"wa_id": wa_id})
    redis = client.app.state.redis_main  # type: ignore[attr-defined]
    code = client.portal.call(redis.get, f"console_otp:{wa_id}").decode()
    assert client.post("/auth/verify", json={"wa_id": wa_id, "code": code}).status_code == 200


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies["web_csrf"]}


_SUB = {
    "endpoint": "https://push.example/xyz",
    "keys": {"p256dh": "the-p256dh-key", "auth": "the-auth-secret"},
    "ua": "test-browser",
}


def test_subscribe_then_delete(client: TestClient, seeded_owner: dict[str, object]) -> None:
    _login(client, str(seeded_owner["owner_wa_id"]))

    created = client.post("/push/subscriptions", json=_SUB, headers=_csrf(client))
    assert created.status_code == 200
    sub_id = created.json()["id"]

    engine = client.app.state.db_engine  # type: ignore[attr-defined]

    async def _count() -> int:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    text("SELECT count(*) FROM push_subscription WHERE id = :id"),
                    {"id": uuid.UUID(sub_id)},
                )
            ).one()
        return int(row[0])

    assert client.portal.call(_count) == 1

    deleted = client.delete(f"/push/subscriptions/{sub_id}", headers=_csrf(client))
    assert deleted.status_code == 204
    assert client.portal.call(_count) == 0


def test_subscribe_requires_auth_and_csrf(
    client: TestClient, seeded_owner: dict[str, object]
) -> None:
    # no session and no CSRF token → rejected (the CSRF gate fires first).
    assert client.post("/push/subscriptions", json=_SUB).status_code in (401, 403)
    _login(client, str(seeded_owner["owner_wa_id"]))
    # logged in but missing the CSRF header → 403.
    assert client.post("/push/subscriptions", json=_SUB).status_code == 403
