"""Space configuration API (E10-T11): GET reads the space's language set,
PATCH updates it and writes an audit row (02 §8 console write-audit).
"""

from fastapi.testclient import TestClient
from sqlalchemy import text


def test_space_get_returns_language_set(
    client: TestClient, auth_headers: dict[str, str], seeded_owner: dict
) -> None:
    resp = client.get("/space", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"]
    assert body["canonical_language"] == "zh"
    assert "zh" in body["language_set"]


def test_space_patch_updates_and_audits(
    client: TestClient, auth_headers: dict[str, str], seeded_owner: dict
) -> None:
    resp = client.patch(
        "/space",
        headers=auth_headers,
        json={"canonical_language": "en", "language_set": ["en", "id"]},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["canonical_language"] == "en"
    assert body["language_set"] == ["en", "id"]

    # The write is audited (02 §8).
    async def _count_audit(space_id: str) -> int:
        async with client.app.state.db_engine.connect() as conn:
            rows = await conn.execute(
                text(
                    "SELECT count(*) FROM audit_log "
                    "WHERE space_id = :sid AND action = 'update_space_config'"
                ),
                {"sid": space_id},
            )
            return int(rows.scalar_one())

    count = client.portal.call(_count_audit, str(seeded_owner["space_id"]))
    assert count == 1


def test_space_requires_auth(client: TestClient) -> None:
    assert client.get("/space").status_code == 401
    assert client.patch("/space", json={"canonical_language": "en"}).status_code == 401
