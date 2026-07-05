"""Frozen-glossary assembly acceptance case (DEVELOPMENT_PLAN.md E3-T06):
only frozen fkb_translation rows for the requested language enter the
glossary, paired with their entry's canonical_text.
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
from worker.translate.glossary import build_frozen_glossary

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


async def _seed_entry(
    conn, space_id: uuid.UUID, canonical_text: str, source: str = "manual_entry"
) -> uuid.UUID:
    entry_id = uuid.uuid4()
    await conn.execute(
        text(
            "INSERT INTO fkb_entry "
            "(id, space_id, layer, level, canonical_text, reason, source, version, status) "
            "VALUES (:id, :space_id, 'l2_standard', 'hard_standard', :canonical_text, "
            "'reason', :source, 1, 'published')"
        ),
        {"id": entry_id, "space_id": space_id, "canonical_text": canonical_text, "source": source},
    )
    return entry_id


async def test_glossary_only_includes_frozen_rows_for_the_requested_language(
    migrated_engine: AsyncEngine,
) -> None:
    space_id = uuid.uuid4()

    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": space_id},
        )
        frozen_entry = await _seed_entry(conn, space_id, "台面清洁标准")
        draft_entry = await _seed_entry(conn, space_id, "奶粉冲泡水温标准")
        other_lang_entry = await _seed_entry(conn, space_id, "婴儿哭闹优先响应")

        await conn.execute(
            text(
                "INSERT INTO fkb_translation (entry_id, space_id, lang, text, state) "
                "VALUES (:entry_id, :space_id, 'en', 'kitchen counter cleaning standard', 'frozen')"
            ),
            {"entry_id": frozen_entry, "space_id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_translation (entry_id, space_id, lang, text, state) "
                "VALUES (:entry_id, :space_id, 'en', 'formula water temperature (draft)', "
                "'machine_draft')"
            ),
            {"entry_id": draft_entry, "space_id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_translation (entry_id, space_id, lang, text, state) "
                "VALUES (:entry_id, :space_id, 'id', 'respons prioritas saat bayi menangis', "
                "'frozen')"
            ),
            {"entry_id": other_lang_entry, "space_id": space_id},
        )

        glossary = await build_frozen_glossary(conn, space_id, "en")

    assert glossary == [("台面清洁标准", "kitchen counter cleaning standard")]
