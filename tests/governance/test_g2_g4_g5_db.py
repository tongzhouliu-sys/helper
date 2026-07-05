"""DB-backed governance cases: G2 tenant/visibility isolation, G4 archived-
episode write rejection, G5 share-grant atomicity. These aggregate the
invariants their origin tasks proved (E1-T06 / E1-T04 / E5-T04) into one
named must-pass governance suite.
"""

import uuid

import pytest
from api.domain.sharing import create_share_grant
from api.repositories.fkb import FkbEntryRepository
from api.repositories.visibility import Viewer, ViewerContext
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine

from api.repositories.tables import communication_event  # isort: skip


async def _seed_space_with_entry(engine: AsyncEngine) -> tuple[uuid.UUID, uuid.UUID]:
    space_id, entry_id = uuid.uuid4(), uuid.uuid4()
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space (id, canonical_language, language_set) "
                "VALUES (:id, 'zh', ARRAY['zh','en'])"
            ),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_entry (id, space_id, layer, level, canonical_text, reason, "
                "source, version, status) VALUES (:id, :space_id, 'l2_standard', 'hard_standard', "
                "'x', 'y', 'manual_entry', 1, 'published')"
            ),
            {"id": entry_id, "space_id": space_id},
        )
    return space_id, entry_id


async def test_g2_cross_tenant_read_is_denied(migrated_engine: AsyncEngine) -> None:
    space_a, entry_a = await _seed_space_with_entry(migrated_engine)
    space_b = uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space (id, canonical_language, language_set) "
                "VALUES (:id, 'zh', ARRAY['zh','en'])"
            ),
            {"id": space_b},
        )
    repo = FkbEntryRepository(migrated_engine)
    visible_to_b = await repo.list_visible(ViewerContext(space_id=space_b, role=Viewer.OWNER))
    assert all(row["id"] != entry_a for row in visible_to_b)


async def test_g4_archived_episode_rejects_writes(migrated_engine: AsyncEngine) -> None:
    space_id, helper_id, episode_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space (id, canonical_language, language_set) "
                "VALUES (:id, 'zh', ARRAY['zh','en'])"
            ),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'helper', 'en', :wa_id, 'active')"
            ),
            {"id": helper_id, "space_id": space_id, "wa_id": f"wa-{helper_id}"},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode (id, space_id, helper_member_id, start_date, "
                "status) VALUES (:id, :space_id, :helper_id, '2026-06-01', 'archived')"
            ),
            {"id": episode_id, "space_id": space_id, "helper_id": helper_id},
        )
    with pytest.raises(Exception):  # noqa: B017, PT011 — trigger RAISE EXCEPTION
        async with migrated_engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO communication_event (id, space_id, episode_id, thread_id, "
                    "event_type, initiator_id, visibility, related_entries, state, delivered_at) "
                    "VALUES (gen_random_uuid(), :space_id, :episode_id, gen_random_uuid(), "
                    "'issue_request', :helper_id, 'both', '{}', 'delivered', now())"
                ),
                {"space_id": space_id, "episode_id": episode_id, "helper_id": helper_id},
            )


async def test_g5_share_grant_is_atomic(migrated_engine: AsyncEngine) -> None:
    space_id, helper_id, episode_id, summary_id = (uuid.uuid4() for _ in range(4))
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space (id, canonical_language, language_set) "
                "VALUES (:id, 'zh', ARRAY['zh','en'])"
            ),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'helper', 'en', :wa_id, 'active')"
            ),
            {"id": helper_id, "space_id": space_id, "wa_id": f"wa-{helper_id}"},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode (id, space_id, helper_member_id, start_date, "
                "status) VALUES (:id, :space_id, :helper_id, '2026-06-01', 'active')"
            ),
            {"id": episode_id, "space_id": space_id, "helper_id": helper_id},
        )
        await conn.execute(
            text(
                "INSERT INTO summary (id, space_id, episode_id, period_type, range_start, "
                "range_end, sections, status) VALUES (:id, :space_id, :episode_id, 'monthly', "
                "'2026-06-01', '2026-06-30', '{}'::jsonb, 'confirmed')"
            ),
            {"id": summary_id, "space_id": space_id, "episode_id": episode_id},
        )

    async with migrated_engine.connect() as conn:
        before = (
            await conn.execute(select(func.count()).select_from(communication_event))
        ).scalar_one()

    # A non-existent granter violates the grant FK; the notice event written
    # first in the same transaction must roll back too.
    with pytest.raises(Exception):  # noqa: B017, PT011 — IntegrityError
        await create_share_grant(
            migrated_engine,
            space_id=space_id,
            granted_by=uuid.uuid4(),
            scope="summary",
            object_id=summary_id,
        )

    async with migrated_engine.connect() as conn:
        after = (
            await conn.execute(select(func.count()).select_from(communication_event))
        ).scalar_one()
    assert after == before
