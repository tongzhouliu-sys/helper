"""seed.py acceptance case (DEVELOPMENT_PLAN.md E1-T09): after seeding, the
owner/helper members exist as status=invited and an active episode links
them. Needs a real, migrated Postgres; skips if unreachable.
"""

import os
import sys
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

REPO_ROOT = Path(__file__).resolve().parents[3]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"

sys.path.insert(0, str(REPO_ROOT / "infra" / "scripts"))
from seed import parse_args, seed  # noqa: E402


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


async def test_seed_creates_space_invited_members_and_active_episode(
    migrated_engine: AsyncEngine, database_url: str
) -> None:
    owner_wa_id = f"owner-{uuid.uuid4()}"
    helper_wa_id = f"helper-{uuid.uuid4()}"
    args = parse_args(
        [
            "--owner-wa-id",
            owner_wa_id,
            "--helper-wa-id",
            helper_wa_id,
            "--database-url",
            database_url,
        ]
    )

    ids = await seed(args)

    async with migrated_engine.connect() as conn:
        space_row = (
            await conn.execute(
                text("SELECT canonical_language, language_set FROM household_space WHERE id = :id"),
                {"id": ids["space_id"]},
            )
        ).one()
        assert space_row.canonical_language == "zh"
        assert list(space_row.language_set) == ["zh", "en"]

        member_rows = (
            await conn.execute(
                text("SELECT wa_id, role, status FROM member WHERE space_id = :space_id"),
                {"space_id": ids["space_id"]},
            )
        ).all()
        by_role = {row.role: row for row in member_rows}
        assert by_role["owner"].wa_id == owner_wa_id
        assert by_role["owner"].status == "invited"
        assert by_role["helper"].wa_id == helper_wa_id
        assert by_role["helper"].status == "invited"

        episode_row = (
            await conn.execute(
                text("SELECT status, helper_member_id FROM employment_episode WHERE id = :id"),
                {"id": ids["episode_id"]},
            )
        ).one()
        assert episode_row.status == "active"
        assert episode_row.helper_member_id == ids["helper_id"]

        entry_row = (
            await conn.execute(
                text("SELECT canonical_text, level, layer, status FROM fkb_entry WHERE id = :id"),
                {"id": ids["fkb_entry_id"]},
            )
        ).one()
        assert "厨房" in entry_row.canonical_text
        assert entry_row.level == "hard_standard"
        assert entry_row.layer == "l2_standard"
        assert entry_row.status == "published"

        embedding_row = (
            await conn.execute(
                text("SELECT space_id FROM fkb_embedding WHERE entry_id = :id"),
                {"id": ids["fkb_entry_id"]},
            )
        ).one()
        assert embedding_row.space_id == ids["space_id"]

        translation_row = (
            await conn.execute(
                text("SELECT lang, state FROM fkb_translation WHERE entry_id = :id"),
                {"id": ids["fkb_entry_id"]},
            )
        ).one()
        assert translation_row.lang == "en"
        assert translation_row.state == "machine_draft"

        consensus_row = (
            await conn.execute(
                text("SELECT state, helper_member_id FROM consensus_state WHERE entry_id = :id"),
                {"id": ids["fkb_entry_id"]},
            )
        ).one()
        assert consensus_row.state == "informed"
        assert consensus_row.helper_member_id == ids["helper_id"]


async def test_seed_writes_default_member_channel_preferences(
    migrated_engine: AsyncEngine, database_url: str
) -> None:
    """V1.1 §3 / E7-T03: the helper defaults to whatsapp=primary (web off),
    the owner is dual-channel (whatsapp primary + web secondary)."""
    args = parse_args(
        [
            "--owner-wa-id",
            f"owner-{uuid.uuid4()}",
            "--helper-wa-id",
            f"helper-{uuid.uuid4()}",
            "--database-url",
            database_url,
        ]
    )

    ids = await seed(args)

    async with migrated_engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT member_id, channel, preference FROM member_channel "
                    "WHERE member_id IN (:owner, :helper)"
                ),
                {"owner": ids["owner_id"], "helper": ids["helper_id"]},
            )
        ).all()

    prefs = {(row.member_id, row.channel): row.preference for row in rows}
    assert prefs[(ids["owner_id"], "whatsapp")] == "primary"
    assert prefs[(ids["owner_id"], "web")] == "secondary"
    assert prefs[(ids["helper_id"], "whatsapp")] == "primary"
    assert prefs[(ids["helper_id"], "web")] == "off"
