"""PDPA consent + deletion (DEVELOPMENT_PLAN.md E6-T05, §8): four-language
disclosure loads; consent is queryable per member; a member deletion job
clears media, embeddings, consensus and redacts PII.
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
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.handlers.binding import bind_member_and_record_consent
from worker.handlers.consent import (
    delete_member_data,
    disclosure_for,
    load_disclosure,
    query_member_consent,
)
from worker.members import find_member_by_wa_id
from worker.outbound import OutboundClient

from unittest.mock import AsyncMock  # isort: skip

ALEMBIC_INI = Path(__file__).resolve().parents[4] / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


def test_disclosure_available_in_four_languages() -> None:
    data = load_disclosure()
    for lang in ("zh", "en", "tl", "id"):
        assert data["disclosure"][lang].strip()
    assert "PDPA" in disclosure_for("en")


def _psycopg_dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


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
async def seeded(migrated_engine: AsyncEngine) -> dict[str, uuid.UUID]:
    space_id, helper_id, episode_id, entry_id = (uuid.uuid4() for _ in range(4))
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, phone_enc, "
                "status) VALUES (:id, :space_id, 'helper', 'en', :wa, 'ENC', 'invited')"
            ),
            {"id": helper_id, "space_id": space_id, "wa": f"wa-{helper_id}"},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode (id, space_id, helper_member_id, start_date, "
                "status) VALUES (:id, :space_id, :helper, '2026-06-01', 'active')"
            ),
            {"id": episode_id, "space_id": space_id, "helper": helper_id},
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_entry (id, space_id, layer, level, canonical_text, reason, "
                "source, version, status) VALUES (:id, :space_id, 'l2_standard', 'hard_standard', "
                "'x', 'y', 'manual_entry', 1, 'published')"
            ),
            {"id": entry_id, "space_id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_embedding (entry_id, space_id, embedding, updated_at) "
                "VALUES (:eid, :space_id, :vec, now())"
            ),
            {"eid": entry_id, "space_id": space_id, "vec": "[" + ",".join(["0.1"] * 1024) + "]"},
        )
        await conn.execute(
            text(
                "INSERT INTO consensus_state (id, space_id, entry_id, helper_member_id, "
                "episode_id, state) VALUES (gen_random_uuid(), :space_id, :eid, :helper, "
                ":episode, 'understood')"
            ),
            {"space_id": space_id, "eid": entry_id, "helper": helper_id, "episode": episode_id},
        )
        await conn.execute(
            text(
                "INSERT INTO media_asset (id, space_id, kind, oss_key) "
                "VALUES (gen_random_uuid(), :space_id, 'voice', 'k1')"
            ),
            {"space_id": space_id},
        )
    return {"space_id": space_id, "helper_id": helper_id}


async def test_consent_is_queryable_per_member(
    migrated_engine: AsyncEngine, seeded: dict[str, uuid.UUID]
) -> None:
    member_row = await find_member_by_wa_id(migrated_engine, f"wa-{seeded['helper_id']}")
    assert member_row is not None
    await bind_member_and_record_consent(
        migrated_engine, OutboundClient(AsyncMock()), member_row, "fallback"
    )
    records = await query_member_consent(migrated_engine, member_id=seeded["helper_id"])
    assert len(records) == 1
    assert str(seeded["helper_id"]) in records[0]["object_ref"]


async def test_member_deletion_clears_data_and_redacts_pii(
    migrated_engine: AsyncEngine, seeded: dict[str, uuid.UUID]
) -> None:
    cleared = await delete_member_data(
        migrated_engine, None, space_id=seeded["space_id"], member_id=seeded["helper_id"]
    )
    assert cleared["consensus_deleted"] == 1
    assert cleared["media_deleted"] == 1
    assert cleared["embeddings_deleted"] == 1
    assert cleared["episodes_archived"] == 1

    async with migrated_engine.connect() as conn:
        (media,) = (
            await conn.execute(
                text("SELECT count(*) FROM media_asset WHERE space_id = :s"),
                {"s": seeded["space_id"]},
            )
        ).one()
        (emb,) = (
            await conn.execute(
                text("SELECT count(*) FROM fkb_embedding WHERE space_id = :s"),
                {"s": seeded["space_id"]},
            )
        ).one()
        (cons,) = (
            await conn.execute(
                text("SELECT count(*) FROM consensus_state WHERE helper_member_id = :m"),
                {"m": seeded["helper_id"]},
            )
        ).one()
        member_row = (
            await conn.execute(
                text("SELECT status, phone_enc, wa_id FROM member WHERE id = :m"),
                {"m": seeded["helper_id"]},
            )
        ).one()
    assert media == 0
    assert emb == 0
    assert cons == 0
    assert member_row.status == "deleted"
    assert member_row.phone_enc is None
    assert member_row.wa_id.startswith("deleted:")
