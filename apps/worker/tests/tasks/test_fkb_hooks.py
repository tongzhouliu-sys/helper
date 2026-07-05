"""FKB publish-hook acceptance case (DEVELOPMENT_PLAN.md E4-T02): the
three-piece hook (translation / embedding / consensus row) plus a
dispatched confirmation task, against a real migrated Postgres.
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
from prompts import PromptLoader
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.llm.client import ChatResult, EmbedResult
from worker.tables import confirmation_task, consensus_state, fkb_embedding, fkb_translation
from worker.tasks.fkb_hooks import run_fkb_publish_hooks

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
    helper_id = uuid.uuid4()
    episode_id = uuid.uuid4()
    entry_id = uuid.uuid4()
    helper_wa_id = f"wa-helper-{helper_id}"

    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space (id, canonical_language, language_set) "
                "VALUES (:id, 'zh', ARRAY['zh', 'en'])"
            ),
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
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'helper', 'en', :wa_id, 'active')"
            ),
            {"id": helper_id, "space_id": space_id, "wa_id": helper_wa_id},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper_id, '2026-01-01', 'active')"
            ),
            {"id": episode_id, "space_id": space_id, "helper_id": helper_id},
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_entry "
                "(id, space_id, layer, level, canonical_text, reason, source, version, status) "
                "VALUES (:id, :space_id, 'l2_standard', 'preference', '无香型洗洁精标准', "
                "'过敏考虑', 'manual_entry', 1, 'published')"
            ),
            {"id": entry_id, "space_id": space_id},
        )

    return {
        "space_id": space_id,
        "helper_id": helper_id,
        "helper_wa_id": helper_wa_id,
        "entry_id": entry_id,
    }


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_llm_client() -> AsyncMock:
    client = AsyncMock()
    client.chat.return_value = ChatResult(
        text="unscented dishwashing liquid standard", prompt_tokens=1, completion_tokens=1
    )
    client.embed.return_value = EmbedResult(vector=[0.1] * 1024, prompt_tokens=1)
    return client


@pytest.fixture
def fake_wa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_message.return_value.id = "wamid.confirm-1"
    return client


async def test_publish_hook_writes_translation_embedding_and_consensus_row(
    migrated_engine: AsyncEngine,
    seeded: dict[str, object],
    prompt_loader: PromptLoader,
    fake_llm_client: AsyncMock,
    fake_wa_client: AsyncMock,
) -> None:
    await run_fkb_publish_hooks(
        migrated_engine,
        fake_llm_client,
        prompt_loader,
        fake_wa_client,
        entry_id=seeded["entry_id"],  # type: ignore[arg-type]
        space_id=seeded["space_id"],  # type: ignore[arg-type]
    )

    async with migrated_engine.connect() as conn:
        translation_row = (
            (
                await conn.execute(
                    select(fkb_translation).where(fkb_translation.c.entry_id == seeded["entry_id"])
                )
            )
            .mappings()
            .one()
        )
        embedding_row = (
            (
                await conn.execute(
                    select(fkb_embedding).where(fkb_embedding.c.entry_id == seeded["entry_id"])
                )
            )
            .mappings()
            .one()
        )
        consensus_row = (
            (
                await conn.execute(
                    select(consensus_state).where(consensus_state.c.entry_id == seeded["entry_id"])
                )
            )
            .mappings()
            .one()
        )
        task_row = (
            (
                await conn.execute(
                    select(confirmation_task).where(
                        confirmation_task.c.entry_id == seeded["entry_id"]
                    )
                )
            )
            .mappings()
            .one()
        )

    assert translation_row["lang"] == "en"
    assert translation_row["text"] == "unscented dishwashing liquid standard"
    assert translation_row["state"] == "machine_draft"

    assert embedding_row["space_id"] == seeded["space_id"]

    assert consensus_row["helper_member_id"] == seeded["helper_id"]
    assert consensus_row["state"] == "informed"

    # preference -> read_receipt: no interactive message needed.
    assert task_row["strength"] == "read_receipt"
    assert task_row["member_id"] == seeded["helper_id"]
    fake_wa_client.send_message.assert_not_called()
