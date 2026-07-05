"""Cycle summaries console API (DEVELOPMENT_PLAN.md E5-T06): list, confirm
(draft → confirmed), enqueue monthly export, and download guard. Auth
required throughout.
"""

import uuid

import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@pytest_asyncio.fixture
async def seeded_summary(migrated_engine: AsyncEngine, seeded_owner: dict) -> dict[str, object]:
    helper_id, episode_id, summary_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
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
        await conn.execute(
            text(
                "INSERT INTO summary (id, space_id, episode_id, period_type, range_start, "
                "range_end, sections, status) VALUES (:id, :space_id, :episode_id, 'monthly', "
                "'2026-06-01', '2026-06-30', '{}'::jsonb, 'draft')"
            ),
            {"id": summary_id, "space_id": seeded_owner["space_id"], "episode_id": episode_id},
        )
    return {"summary_id": summary_id}


def test_list_requires_auth(client: TestClient) -> None:
    assert client.get("/summaries").status_code == 401


def test_list_returns_seeded_summary(
    client: TestClient, auth_headers: dict[str, str], seeded_summary: dict
) -> None:
    rows = client.get("/summaries", headers=auth_headers).json()
    assert any(r["id"] == str(seeded_summary["summary_id"]) for r in rows)


def test_confirm_flips_status(
    client: TestClient, auth_headers: dict[str, str], seeded_summary: dict
) -> None:
    resp = client.post(f"/summaries/{seeded_summary['summary_id']}/confirm", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmed"


def test_export_enqueues_job(
    client: TestClient, auth_headers: dict[str, str], seeded_summary: dict
) -> None:
    resp = client.post(f"/summaries/{seeded_summary['summary_id']}/export", headers=auth_headers)
    assert resp.status_code == 202
    enqueue = client.app.state.arq_pool.enqueue_job  # type: ignore[attr-defined]
    assert enqueue.await_args.args[0] == "run_export_monthly_summary"


def test_download_without_export_is_404(
    client: TestClient, auth_headers: dict[str, str], seeded_summary: dict
) -> None:
    resp = client.get(
        f"/summaries/{seeded_summary['summary_id']}/export/download", headers=auth_headers
    )
    assert resp.status_code == 404
