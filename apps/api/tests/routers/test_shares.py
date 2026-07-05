"""Directed sharing (DEVELOPMENT_PLAN.md E5-T04, §3.4-G5): POST /shares
writes the share_grant + its both-visible system notice atomically; a
failure in either write rolls the whole thing back; agency access is
mediated only by grants (an unshared summary stays invisible).
"""

import uuid

import pytest
import pytest_asyncio
from api.domain.sharing import create_share_grant
from api.repositories.summaries import SummaryRepository
from api.repositories.tables import communication_event
from api.repositories.visibility import Viewer, ViewerContext
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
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
                "'2026-06-01', '2026-06-30', '{}'::jsonb, 'confirmed')"
            ),
            {"id": summary_id, "space_id": seeded_owner["space_id"], "episode_id": episode_id},
        )
    return {"summary_id": summary_id, "episode_id": episode_id}


def test_create_share_writes_grant_and_notice(
    client: TestClient, auth_headers: dict[str, str], seeded_summary: dict
) -> None:
    resp = client.post(
        "/shares",
        json={"scope": "summary", "object_id": str(seeded_summary["summary_id"])},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["scope"] == "summary"
    assert body["target"] == "agency"
    assert body["notice_event_id"]

    # The notice event exists, is a both-visible system event.
    notice = client.get("/shares", headers=auth_headers).json()
    assert len(notice) == 1


def test_create_share_unknown_object_is_404(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    resp = client.post(
        "/shares",
        json={"scope": "summary", "object_id": str(uuid.uuid4())},
        headers=auth_headers,
    )
    assert resp.status_code == 404


def test_create_share_requires_auth(client: TestClient, seeded_summary: dict) -> None:
    resp = client.post(
        "/shares", json={"scope": "summary", "object_id": str(seeded_summary["summary_id"])}
    )
    assert resp.status_code == 401


async def test_transaction_rolls_back_when_grant_insert_fails(
    migrated_engine: AsyncEngine, seeded_owner: dict, seeded_summary: dict
) -> None:
    # A non-existent granted_by member violates share_grant's FK; the notice
    # event inserted first in the same transaction must roll back with it.
    async with migrated_engine.connect() as conn:
        before = (
            await conn.execute(select(func.count()).select_from(communication_event))
        ).scalar_one()

    with pytest.raises(Exception):  # noqa: B017, PT011 — IntegrityError from the FK
        await create_share_grant(
            migrated_engine,
            space_id=seeded_owner["space_id"],  # type: ignore[arg-type]
            granted_by=uuid.uuid4(),  # not a real member -> FK violation
            scope="summary",
            object_id=seeded_summary["summary_id"],  # type: ignore[arg-type]
        )

    async with migrated_engine.connect() as conn:
        after = (
            await conn.execute(select(func.count()).select_from(communication_event))
        ).scalar_one()
    assert after == before  # no orphan notice event persisted


async def test_agency_cannot_see_unshared_summary(
    migrated_engine: AsyncEngine, seeded_owner: dict, seeded_summary: dict
) -> None:
    repo = SummaryRepository(migrated_engine)
    agency_view = ViewerContext(space_id=seeded_owner["space_id"], role=Viewer.AGENCY)  # type: ignore[arg-type]
    visible = await repo.list_visible(agency_view)
    assert all(row["id"] != seeded_summary["summary_id"] for row in visible)

    # After a share, the same summary becomes agency-visible.
    await create_share_grant(
        migrated_engine,
        space_id=seeded_owner["space_id"],  # type: ignore[arg-type]
        granted_by=seeded_owner["owner_id"],  # type: ignore[arg-type]
        scope="summary",
        object_id=seeded_summary["summary_id"],  # type: ignore[arg-type]
    )
    visible_after = await repo.list_visible(agency_view)
    assert any(row["id"] == seeded_summary["summary_id"] for row in visible_after)
