"""FKB lifecycle acceptance case (DEVELOPMENT_PLAN.md E4-T02): publish
enqueues the hook job with the right ids; revise creates a new version
linked to the superseded (but still queryable) old one; retire flips
status; unknown entries raise rather than silently no-op.
"""

import os
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock

import psycopg
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from api.domain.fkb_lifecycle import (
    PUBLISH_HOOK_JOB_NAME,
    EntryNotFoundError,
    propose_entry,
    publish_entry,
    retire_entry,
    revise_entry,
)
from api.repositories.tables import fkb_entry
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

ALEMBIC_INI = Path(__file__).resolve().parents[4] / "infra" / "alembic" / "alembic.ini"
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
async def space_id(migrated_engine: AsyncEngine) -> uuid.UUID:
    new_id = uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": new_id},
        )
    return new_id


@pytest.fixture
def arq_pool() -> AsyncMock:
    return AsyncMock()


async def test_propose_creates_a_first_version_proposed_entry(
    migrated_engine: AsyncEngine, space_id: uuid.UUID
) -> None:
    entry_id = await propose_entry(
        migrated_engine,
        space_id=space_id,
        layer="l2_standard",
        level="hard_standard",
        canonical_text="台面清洁标准",
        reason="卫生要求",
        source="manual_entry",
    )

    async with migrated_engine.connect() as conn:
        row = (
            (await conn.execute(select(fkb_entry).where(fkb_entry.c.id == entry_id)))
            .mappings()
            .one()
        )
    assert row["status"] == "proposed"
    assert row["version"] == 1
    assert row["parent_id"] is None


async def test_publish_flips_status_and_enqueues_the_hook_job(
    migrated_engine: AsyncEngine, space_id: uuid.UUID, arq_pool: AsyncMock
) -> None:
    entry_id = await propose_entry(
        migrated_engine,
        space_id=space_id,
        layer="l2_standard",
        level="hard_standard",
        canonical_text="台面清洁标准",
        reason="卫生要求",
        source="manual_entry",
    )

    await publish_entry(migrated_engine, arq_pool, space_id=space_id, entry_id=entry_id)

    async with migrated_engine.connect() as conn:
        row = (
            (await conn.execute(select(fkb_entry).where(fkb_entry.c.id == entry_id)))
            .mappings()
            .one()
        )
    assert row["status"] == "published"
    arq_pool.enqueue_job.assert_awaited_once_with(
        PUBLISH_HOOK_JOB_NAME, entry_id=str(entry_id), space_id=str(space_id)
    )


async def test_publish_unknown_entry_raises(
    migrated_engine: AsyncEngine, space_id: uuid.UUID, arq_pool: AsyncMock
) -> None:
    with pytest.raises(EntryNotFoundError):
        await publish_entry(migrated_engine, arq_pool, space_id=space_id, entry_id=uuid.uuid4())
    arq_pool.enqueue_job.assert_not_called()


async def test_revise_creates_new_version_and_old_stays_queryable_as_superseded(
    migrated_engine: AsyncEngine, space_id: uuid.UUID, arq_pool: AsyncMock
) -> None:
    entry_id = await propose_entry(
        migrated_engine,
        space_id=space_id,
        layer="l2_standard",
        level="hard_standard",
        canonical_text="台面清洁标准",
        reason="卫生要求",
        source="manual_entry",
    )
    await publish_entry(migrated_engine, arq_pool, space_id=space_id, entry_id=entry_id)

    new_id = await revise_entry(
        migrated_engine,
        arq_pool,
        space_id=space_id,
        entry_id=entry_id,
        canonical_text="台面清洁标准（修订版）",
        reason="补充说明",
    )

    async with migrated_engine.connect() as conn:
        old_row = (
            (await conn.execute(select(fkb_entry).where(fkb_entry.c.id == entry_id)))
            .mappings()
            .one()
        )
        new_row = (
            (await conn.execute(select(fkb_entry).where(fkb_entry.c.id == new_id))).mappings().one()
        )

    assert old_row["status"] == "superseded"
    assert new_row["status"] == "published"
    assert new_row["version"] == old_row["version"] + 1
    assert new_row["parent_id"] == entry_id
    assert new_row["canonical_text"] == "台面清洁标准（修订版）"
    arq_pool.enqueue_job.assert_awaited_with(
        PUBLISH_HOOK_JOB_NAME, entry_id=str(new_id), space_id=str(space_id)
    )


async def test_retire_flips_status(migrated_engine: AsyncEngine, space_id: uuid.UUID) -> None:
    entry_id = await propose_entry(
        migrated_engine,
        space_id=space_id,
        layer="l2_standard",
        level="preference",
        canonical_text="无香型洗洁精",
        reason="过敏考虑",
        source="manual_entry",
    )

    await retire_entry(migrated_engine, space_id=space_id, entry_id=entry_id)

    async with migrated_engine.connect() as conn:
        row = (
            (await conn.execute(select(fkb_entry).where(fkb_entry.c.id == entry_id)))
            .mappings()
            .one()
        )
    assert row["status"] == "retired"


async def test_retire_unknown_entry_raises(
    migrated_engine: AsyncEngine, space_id: uuid.UUID
) -> None:
    with pytest.raises(EntryNotFoundError):
        await retire_entry(migrated_engine, space_id=space_id, entry_id=uuid.uuid4())
