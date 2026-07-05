"""Pilot onboarding CLI (DEVELOPMENT_PLAN.md E6-T07): create_pilot_space
creates a space + owner/helper members (invited) + an active episode, and
parse_args requires the wa_ids. Needs a migrated Postgres; skips if
unreachable.
"""

import os
import sys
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
sys.path.insert(0, str(REPO_ROOT / "infra" / "scripts"))

import onboard_space  # noqa: E402

DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


def _dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    try:
        with psycopg.connect(_dsn(url), connect_timeout=2):
            pass
    except psycopg.OperationalError as exc:
        pytest.skip(f"no reachable Postgres at {url}: {exc}")
    return url


@pytest_asyncio.fixture
async def migrated_engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    config = Config(str(REPO_ROOT / "infra" / "alembic" / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = create_async_engine(database_url)
    try:
        yield engine
    finally:
        await engine.dispose()


async def test_create_pilot_space_creates_space_members_episode(
    migrated_engine: AsyncEngine, database_url: str
) -> None:
    result = await onboard_space.create_pilot_space(
        database_url,
        owner_wa_id="6591110000",
        helper_wa_id="6591110001",
        canonical_language="zh",
        language_set=("zh", "en", "id"),
        helper_language="id",
    )

    async with migrated_engine.connect() as conn:
        members = (
            (
                await conn.execute(
                    text(
                        "SELECT role, preferred_language, status FROM member "
                        "WHERE space_id = :sid ORDER BY role"
                    ),
                    {"sid": result.space_id},
                )
            )
            .mappings()
            .all()
        )
        (episode_status,) = (
            await conn.execute(
                text("SELECT status FROM employment_episode WHERE id = :eid"),
                {"eid": result.episode_id},
            )
        ).one()

    roles = {m["role"]: m for m in members}
    assert set(roles) == {"owner", "helper"}
    assert roles["owner"]["status"] == "invited"
    assert roles["helper"]["preferred_language"] == "id"
    assert episode_status == "active"


def test_parse_args_defaults() -> None:
    args = onboard_space.parse_args(["--owner-wa-id", "a", "--helper-wa-id", "b"])
    assert args.owner_wa_id == "a"
    assert args.canonical_language == "zh"
    assert args.helper_language == "en"


def test_main_requires_wa_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x:y@localhost/z")
    with pytest.raises(SystemExit):
        onboard_space.main([])  # no wa_ids, non-interactive
