"""Onboarding pack management API (DEVELOPMENT_PLAN.md E5-T03): start +
advance enqueue worker jobs; progress reads live from consensus_state;
auth is required; advancing before a plan exists is a 404.
"""

import uuid

import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@pytest_asyncio.fixture
async def seeded_episode(migrated_engine: AsyncEngine, seeded_owner: dict) -> dict[str, object]:
    helper_id, episode_id = uuid.uuid4(), uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'helper', 'en', :wa_id, 'active')"
            ),
            {"id": helper_id, "space_id": seeded_owner["space_id"], "wa_id": f"wa-{helper_id}"},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper_id, '2026-06-01', 'active')"
            ),
            {"id": episode_id, "space_id": seeded_owner["space_id"], "helper_id": helper_id},
        )
    return {"episode_id": episode_id, "helper_id": helper_id}


def test_onboarding_requires_authorization(client: TestClient, seeded_episode: dict) -> None:
    resp = client.post(f"/episodes/{seeded_episode['episode_id']}/onboarding")
    assert resp.status_code == 401


def test_start_onboarding_enqueues_create_job(
    client: TestClient, auth_headers: dict[str, str], seeded_episode: dict
) -> None:
    resp = client.post(f"/episodes/{seeded_episode['episode_id']}/onboarding", headers=auth_headers)
    assert resp.status_code == 202
    enqueue = client.app.state.arq_pool.enqueue_job  # type: ignore[attr-defined]
    assert enqueue.await_count == 1
    assert enqueue.await_args.args[0] == "run_create_onboarding_plan"


def test_advance_without_plan_is_404(
    client: TestClient, auth_headers: dict[str, str], seeded_episode: dict
) -> None:
    resp = client.post(
        f"/episodes/{seeded_episode['episode_id']}/onboarding/advance",
        json={"day_offset": 0},
        headers=auth_headers,
    )
    assert resp.status_code == 404


def test_get_onboarding_before_start_is_empty(
    client: TestClient, auth_headers: dict[str, str], seeded_episode: dict
) -> None:
    resp = client.get(f"/episodes/{seeded_episode['episode_id']}/onboarding", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["plan_id"] is None
    assert body["slices"] == []
    assert body["progress"] == {}


def test_onboarding_unknown_episode_is_404(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    resp = client.get(f"/episodes/{uuid.uuid4()}/onboarding", headers=auth_headers)
    assert resp.status_code == 404
