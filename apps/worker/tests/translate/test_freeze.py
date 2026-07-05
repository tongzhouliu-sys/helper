"""Freeze-on-first-understood acceptance case (DEVELOPMENT_PLAN.md
E3-T06): the first call freezes a machine_draft row and stamps
frozen_by_event_id; a second call for the same entry+lang is a no-op.
"""

import os
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import psycopg
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.tables import fkb_translation
from worker.translate.freeze import freeze_translation_if_first_understood

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


def _psycopg_dsn(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://")


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    try:
        with psycopg.connect(_psycopg_dsn(url), connect_timeout=2):
            pass
    except psycopg.OperationalError as exc:
        pytest.skip(f"no reachable Postgres at {url}: {exc}")
    return url


@pytest_asyncio.fixture
async def migrated_engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")

    engine = create_async_engine(database_url)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def seeded(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    episode_id = uuid.uuid4()
    entry_id = uuid.uuid4()
    event_id = uuid.uuid4()

    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'owner', 'zh', :wa_id, 'active')"
            ),
            {"id": owner_id, "space_id": space_id, "wa_id": f"wa-owner-{owner_id}"},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper_id, '2026-01-01', 'active')"
            ),
            {"id": episode_id, "space_id": space_id, "helper_id": owner_id},
        )
        await conn.execute(
            text(
                "INSERT INTO communication_event "
                "(id, space_id, episode_id, thread_id, event_type, initiator_id) "
                "VALUES (:id, :space_id, :episode_id, gen_random_uuid(), "
                "'issue_request', :initiator_id)"
            ),
            {
                "id": event_id,
                "space_id": space_id,
                "episode_id": episode_id,
                "initiator_id": owner_id,
            },
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_entry "
                "(id, space_id, layer, level, canonical_text, reason, source, version, status) "
                "VALUES (:id, :space_id, 'l2_standard', 'hard_standard', '台面清洁标准', "
                "'卫生要求', 'manual_entry', 1, 'published')"
            ),
            {"id": entry_id, "space_id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_translation (entry_id, space_id, lang, text, state) "
                "VALUES (:entry_id, :space_id, 'en', 'kitchen counter cleaning standard', "
                "'machine_draft')"
            ),
            {"entry_id": entry_id, "space_id": space_id},
        )

    return {"space_id": space_id, "entry_id": entry_id, "event_id": event_id}


async def _fetch_row(engine: AsyncEngine, entry_id: uuid.UUID, lang: str) -> dict[str, object]:
    async with engine.connect() as conn:
        row = (
            (
                await conn.execute(
                    select(fkb_translation).where(
                        fkb_translation.c.entry_id == entry_id, fkb_translation.c.lang == lang
                    )
                )
            )
            .mappings()
            .one()
        )
    return dict(row)


async def test_first_call_freezes_and_stamps_the_evidence_event(
    migrated_engine: AsyncEngine, seeded: dict[str, object]
) -> None:
    async with migrated_engine.begin() as conn:
        froze = await freeze_translation_if_first_understood(
            conn,
            entry_id=seeded["entry_id"],  # type: ignore[arg-type]
            lang="en",
            frozen_by_event_id=seeded["event_id"],  # type: ignore[arg-type]
        )

    assert froze is True
    row = await _fetch_row(migrated_engine, seeded["entry_id"], "en")  # type: ignore[arg-type]
    assert row["state"] == "frozen"
    assert row["frozen_by_event_id"] == seeded["event_id"]


async def test_second_call_is_a_no_op(
    migrated_engine: AsyncEngine, seeded: dict[str, object]
) -> None:
    async with migrated_engine.begin() as conn:
        await freeze_translation_if_first_understood(
            conn,
            entry_id=seeded["entry_id"],  # type: ignore[arg-type]
            lang="en",
            frozen_by_event_id=seeded["event_id"],  # type: ignore[arg-type]
        )

    other_event_id = uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO communication_event "
                "(id, space_id, episode_id, thread_id, event_type, initiator_id) "
                "SELECT :id, space_id, episode_id, gen_random_uuid(), event_type, initiator_id "
                "FROM communication_event WHERE id = :existing_id"
            ),
            {"id": other_event_id, "existing_id": seeded["event_id"]},
        )
        froze_again = await freeze_translation_if_first_understood(
            conn,
            entry_id=seeded["entry_id"],  # type: ignore[arg-type]
            lang="en",
            frozen_by_event_id=other_event_id,
        )

    assert froze_again is False
    row = await _fetch_row(migrated_engine, seeded["entry_id"], "en")  # type: ignore[arg-type]
    # still stamped with the *original* freezing event, not the second call's.
    assert row["frozen_by_event_id"] == seeded["event_id"]
