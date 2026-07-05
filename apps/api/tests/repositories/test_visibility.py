"""G2 acceptance cases (DEVELOPMENT_PLAN.md E1-T06): cross-tenant reads,
a helper reading another helper's episode, and agency reading an
unshared object must all come back empty.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from uuid import UUID

import pytest
from api.repositories.consensus import ConsensusStateRepository
from api.repositories.events import EventRepository
from api.repositories.fkb import FkbEntryRepository
from api.repositories.shares import ShareGrantRepository
from api.repositories.summaries import SummaryRepository
from api.repositories.tables import (
    communication_event,
    consensus_state,
    employment_episode,
    fkb_entry,
    household_space,
    member,
    share_grant,
    summary,
)
from api.repositories.visibility import Viewer, ViewerContext
from sqlalchemy.ext.asyncio import AsyncEngine


@dataclass(frozen=True)
class Scenario:
    space_id: UUID
    owner_id: UUID
    helper_a_id: UUID
    helper_b_id: UUID
    episode_a_id: UUID
    episode_b_id: UUID
    thread_a: UUID
    thread_b: UUID
    event_a_id: UUID
    event_b_id: UUID
    entry_id: UUID
    summary_a_id: UUID
    summary_b_id: UUID


@pytest.fixture
async def scenario(migrated_engine: AsyncEngine) -> Scenario:
    """Two helpers, two episodes, one space; only episode A's thread and
    summary are shared with the agency."""
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    helper_a_id = uuid.uuid4()
    helper_b_id = uuid.uuid4()
    episode_a_id = uuid.uuid4()
    episode_b_id = uuid.uuid4()
    thread_a, thread_b = uuid.uuid4(), uuid.uuid4()
    event_a_id, event_b_id = uuid.uuid4(), uuid.uuid4()
    entry_id = uuid.uuid4()
    consensus_a_id = uuid.uuid4()
    consensus_b_id = uuid.uuid4()
    summary_a_id, summary_b_id = uuid.uuid4(), uuid.uuid4()
    grant_thread_id = uuid.uuid4()
    grant_summary_id = uuid.uuid4()

    now = date(2026, 1, 1)

    async with migrated_engine.begin() as conn:
        await conn.execute(
            household_space.insert().values(
                id=space_id,
                canonical_language="zh",
                language_set=["zh", "en"],
                config={},
            )
        )
        await conn.execute(
            member.insert().values(
                [
                    dict(
                        id=owner_id,
                        space_id=space_id,
                        role="owner",
                        preferred_language="zh",
                        wa_id=f"wa-owner-{owner_id}",
                        status="active",
                    ),
                    dict(
                        id=helper_a_id,
                        space_id=space_id,
                        role="helper",
                        preferred_language="id",
                        wa_id=f"wa-helper-a-{helper_a_id}",
                        status="active",
                    ),
                    dict(
                        id=helper_b_id,
                        space_id=space_id,
                        role="helper",
                        preferred_language="tl",
                        wa_id=f"wa-helper-b-{helper_b_id}",
                        status="active",
                    ),
                ]
            )
        )
        await conn.execute(
            employment_episode.insert().values(
                [
                    dict(
                        id=episode_a_id,
                        space_id=space_id,
                        helper_member_id=helper_a_id,
                        start_date=now,
                        status="active",
                    ),
                    dict(
                        id=episode_b_id,
                        space_id=space_id,
                        helper_member_id=helper_b_id,
                        start_date=now,
                        status="active",
                    ),
                ]
            )
        )
        await conn.execute(
            communication_event.insert().values(
                [
                    dict(
                        id=event_a_id,
                        space_id=space_id,
                        episode_id=episode_a_id,
                        thread_id=thread_a,
                        event_type="issue_request",
                        initiator_id=owner_id,
                        visibility="both",
                        related_entries=[],
                        state="delivered",
                    ),
                    dict(
                        id=event_b_id,
                        space_id=space_id,
                        episode_id=episode_b_id,
                        thread_id=thread_b,
                        event_type="issue_request",
                        initiator_id=owner_id,
                        visibility="both",
                        related_entries=[],
                        state="delivered",
                    ),
                ]
            )
        )
        await conn.execute(
            fkb_entry.insert().values(
                id=entry_id,
                space_id=space_id,
                layer="l2_standard",
                level="hard_standard",
                canonical_text="厨房台面每日擦拭一次",
                reason="防止油渍堆积",
                source="manual_entry",
                version=1,
                status="published",
            )
        )
        await conn.execute(
            consensus_state.insert().values(
                [
                    dict(
                        id=consensus_a_id,
                        space_id=space_id,
                        entry_id=entry_id,
                        helper_member_id=helper_a_id,
                        episode_id=episode_a_id,
                        state="informed",
                    ),
                    dict(
                        id=consensus_b_id,
                        space_id=space_id,
                        entry_id=entry_id,
                        helper_member_id=helper_b_id,
                        episode_id=episode_b_id,
                        state="informed",
                    ),
                ]
            )
        )
        await conn.execute(
            summary.insert().values(
                [
                    dict(
                        id=summary_a_id,
                        space_id=space_id,
                        episode_id=episode_a_id,
                        period_type="weekly",
                        range_start=now,
                        range_end=now,
                        sections={},
                        status="confirmed",
                    ),
                    dict(
                        id=summary_b_id,
                        space_id=space_id,
                        episode_id=episode_b_id,
                        period_type="weekly",
                        range_start=now,
                        range_end=now,
                        sections={},
                        status="confirmed",
                    ),
                ]
            )
        )
        await conn.execute(
            share_grant.insert().values(
                [
                    dict(
                        id=grant_thread_id,
                        space_id=space_id,
                        scope="thread",
                        target="agency",
                        object_id=thread_a,
                        granted_by=owner_id,
                        notice_event_id=event_a_id,
                    ),
                    dict(
                        id=grant_summary_id,
                        space_id=space_id,
                        scope="summary",
                        target="agency",
                        object_id=summary_a_id,
                        granted_by=owner_id,
                        notice_event_id=event_a_id,
                    ),
                ]
            )
        )

    return Scenario(
        space_id=space_id,
        owner_id=owner_id,
        helper_a_id=helper_a_id,
        helper_b_id=helper_b_id,
        episode_a_id=episode_a_id,
        episode_b_id=episode_b_id,
        thread_a=thread_a,
        thread_b=thread_b,
        event_a_id=event_a_id,
        event_b_id=event_b_id,
        entry_id=entry_id,
        summary_a_id=summary_a_id,
        summary_b_id=summary_b_id,
    )


# --- communication_event ------------------------------------------------


async def test_owner_sees_every_episode_in_their_space(
    migrated_engine: AsyncEngine, scenario: Scenario
) -> None:
    repo = EventRepository(migrated_engine)
    rows = await repo.list_visible(ViewerContext(scenario.space_id, Viewer.OWNER))
    assert {row["id"] for row in rows} == {scenario.event_a_id, scenario.event_b_id}


async def test_helper_does_not_see_another_helpers_episode(
    migrated_engine: AsyncEngine, scenario: Scenario
) -> None:
    repo = EventRepository(migrated_engine)
    rows = await repo.list_visible(
        ViewerContext(scenario.space_id, Viewer.HELPER, member_id=scenario.helper_a_id)
    )
    ids = {row["id"] for row in rows}
    assert ids == {scenario.event_a_id}
    assert scenario.event_b_id not in ids


async def test_cross_tenant_read_returns_nothing(
    migrated_engine: AsyncEngine, scenario: Scenario
) -> None:
    repo = EventRepository(migrated_engine)
    other_space_id = uuid.uuid4()
    rows = await repo.list_visible(ViewerContext(other_space_id, Viewer.OWNER))
    assert rows == []


async def test_agency_sees_only_the_shared_thread(
    migrated_engine: AsyncEngine, scenario: Scenario
) -> None:
    repo = EventRepository(migrated_engine)
    rows = await repo.list_visible(ViewerContext(scenario.space_id, Viewer.AGENCY))
    ids = {row["id"] for row in rows}
    assert ids == {scenario.event_a_id}
    assert scenario.event_b_id not in ids


# --- fkb_entry / consensus_state / summary / share_grant -----------------


async def test_fkb_entry_cross_tenant_rejected(
    migrated_engine: AsyncEngine, scenario: Scenario
) -> None:
    repo = FkbEntryRepository(migrated_engine)
    assert await repo.list_visible(ViewerContext(uuid.uuid4(), Viewer.OWNER)) == []


async def test_fkb_entry_agency_has_no_access(
    migrated_engine: AsyncEngine, scenario: Scenario
) -> None:
    repo = FkbEntryRepository(migrated_engine)
    assert await repo.list_visible(ViewerContext(scenario.space_id, Viewer.AGENCY)) == []


async def test_consensus_state_helper_sees_only_their_own_row(
    migrated_engine: AsyncEngine, scenario: Scenario
) -> None:
    repo = ConsensusStateRepository(migrated_engine)
    rows = await repo.list_visible(
        ViewerContext(scenario.space_id, Viewer.HELPER, member_id=scenario.helper_a_id)
    )
    assert {row["helper_member_id"] for row in rows} == {scenario.helper_a_id}


async def test_summary_agency_sees_only_shared_summary(
    migrated_engine: AsyncEngine, scenario: Scenario
) -> None:
    repo = SummaryRepository(migrated_engine)
    rows = await repo.list_visible(ViewerContext(scenario.space_id, Viewer.AGENCY))
    ids = {row["id"] for row in rows}
    assert ids == {scenario.summary_a_id}
    assert scenario.summary_b_id not in ids


async def test_share_grant_agency_cannot_browse_grants(
    migrated_engine: AsyncEngine, scenario: Scenario
) -> None:
    repo = ShareGrantRepository(migrated_engine)
    assert await repo.list_visible(ViewerContext(scenario.space_id, Viewer.AGENCY)) == []


async def test_share_grant_owner_sees_grants_in_their_space(
    migrated_engine: AsyncEngine, scenario: Scenario
) -> None:
    repo = ShareGrantRepository(migrated_engine)
    rows = await repo.list_visible(ViewerContext(scenario.space_id, Viewer.OWNER))
    assert len(rows) == 2
