"""Employee export API (DEVELOPMENT_PLAN.md E5-T05): POST enqueues the
worker export job for a helper in the space; unknown/foreign members 404;
auth required.
"""

import uuid

import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@pytest_asyncio.fixture
async def seeded_helper(migrated_engine: AsyncEngine, seeded_owner: dict) -> dict[str, object]:
    helper_id = uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'helper', 'en', :wa_id, 'active')"
            ),
            {"id": helper_id, "space_id": seeded_owner["space_id"], "wa_id": f"wa-{helper_id}"},
        )
    return {"helper_id": helper_id}


def test_export_requires_auth(client: TestClient, seeded_helper: dict) -> None:
    resp = client.post(f"/export/helper/{seeded_helper['helper_id']}")
    assert resp.status_code == 401


def test_export_enqueues_job(
    client: TestClient, auth_headers: dict[str, str], seeded_helper: dict
) -> None:
    resp = client.post(f"/export/helper/{seeded_helper['helper_id']}", headers=auth_headers)
    assert resp.status_code == 202
    enqueue = client.app.state.arq_pool.enqueue_job  # type: ignore[attr-defined]
    assert enqueue.await_count == 1
    assert enqueue.await_args.args[0] == "run_helper_export"


def test_export_unknown_helper_is_404(client: TestClient, auth_headers: dict[str, str]) -> None:
    resp = client.post(f"/export/helper/{uuid.uuid4()}", headers=auth_headers)
    assert resp.status_code == 404
