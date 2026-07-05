"""Translation-asset lookup acceptance case (DEVELOPMENT_PLAN.md E3-T06):
exact/regularized matches against fkb_translation (frozen only, entry-
scoped) and phrase_asset (space-wide), against a real migrated Postgres.
Skips if unreachable, same pattern as tests/test_delivery.py.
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
from worker.translate.assets import (
    find_frozen_translation,
    find_phrase_asset_translation,
    normalize_text,
)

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


def test_normalize_text_collapses_whitespace_only() -> None:
    assert normalize_text("  台面   清洁标准  ") == "台面 清洁标准"
    assert normalize_text("kitchen  counter\nstandard") == "kitchen counter standard"


@pytest_asyncio.fixture
async def seeded_space(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id = uuid.uuid4()
    entry_id = uuid.uuid4()

    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": space_id},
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

    return {"space_id": space_id, "entry_id": entry_id}


async def test_find_frozen_translation_returns_only_frozen_state(
    migrated_engine: AsyncEngine, seeded_space: dict[str, object]
) -> None:
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO fkb_translation (entry_id, space_id, lang, text, state) "
                "VALUES (:entry_id, :space_id, 'en', 'kitchen counter cleaning standard (draft)', "
                "'machine_draft')"
            ),
            seeded_space,
        )

        assert await find_frozen_translation(conn, seeded_space["entry_id"], "en") is None  # type: ignore[arg-type]

        await conn.execute(
            text(
                "INSERT INTO fkb_translation (entry_id, space_id, lang, text, state) "
                "VALUES (:entry_id, :space_id, 'en', 'kitchen counter cleaning standard', 'frozen')"
            ),
            seeded_space,
        )

        frozen = await find_frozen_translation(conn, seeded_space["entry_id"], "en")  # type: ignore[arg-type]
        assert frozen == "kitchen counter cleaning standard"


async def test_find_phrase_asset_translation_matches_normalized_text(
    migrated_engine: AsyncEngine, seeded_space: dict[str, object]
) -> None:
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO phrase_asset (id, space_id, canonical_text, translations) "
                "VALUES (:id, :space_id, '辛苦了', :translations)"
            ),
            {
                "id": uuid.uuid4(),
                "space_id": seeded_space["space_id"],
                "translations": '{"en": "thanks for your hard work"}',
            },
        )

        hit = await find_phrase_asset_translation(
            conn,
            seeded_space["space_id"],  # type: ignore[arg-type]
            "  辛苦了  ",
            "en",
        )
        assert hit == "thanks for your hard work"

        assert (
            await find_phrase_asset_translation(
                conn,
                seeded_space["space_id"],  # type: ignore[arg-type]
                "辛苦了",
                "id",
            )
            is None
        )
        assert (
            await find_phrase_asset_translation(
                conn,
                seeded_space["space_id"],  # type: ignore[arg-type]
                "完全不同的话",
                "en",
            )
            is None
        )
