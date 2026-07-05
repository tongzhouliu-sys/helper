"""U3 full-version acceptance case (DEVELOPMENT_PLAN.md E3-T06): asset-
first reuse before any LLM call, and — the acceptance criterion — the
same entry's second delivery reuses the frozen translation verbatim
with no further LLM call. Also checks the frozen-glossary is actually
what reaches the LLM prompt for a miss (term-consistency assertion).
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
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.llm.client import ChatResult
from worker.translate.reuse import translate_with_reuse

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


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest_asyncio.fixture
async def seeded_entry(migrated_engine: AsyncEngine) -> dict[str, object]:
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


async def test_first_delivery_misses_assets_and_calls_llm_with_glossary(
    migrated_engine: AsyncEngine, seeded_entry: dict[str, object], prompt_loader: PromptLoader
) -> None:
    # a *different* entry's frozen translation should still populate the
    # glossary passed to the LLM (term-consistency assertion).
    async with migrated_engine.begin() as conn:
        other_entry_id = uuid.uuid4()
        await conn.execute(
            text(
                "INSERT INTO fkb_entry "
                "(id, space_id, layer, level, canonical_text, reason, source, version, status) "
                "VALUES (:id, :space_id, 'l2_standard', 'preference', '无香型洗洁精标准', "
                "'过敏考虑', 'manual_entry', 1, 'published')"
            ),
            {"id": other_entry_id, "space_id": seeded_entry["space_id"]},
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_translation (entry_id, space_id, lang, text, state) "
                "VALUES (:entry_id, :space_id, 'en', 'unscented dishwashing liquid standard', "
                "'frozen')"
            ),
            {"entry_id": other_entry_id, "space_id": seeded_entry["space_id"]},
        )

        fake_llm_client = AsyncMock()
        fake_llm_client.chat.return_value = ChatResult(
            text="kitchen counter cleaning standard", prompt_tokens=1, completion_tokens=1
        )

        result = await translate_with_reuse(
            fake_llm_client,
            prompt_loader,
            conn,
            space_id=seeded_entry["space_id"],  # type: ignore[arg-type]
            source_lang="zh",
            target_lang="en",
            source_text="台面清洁标准",
            entry_id=seeded_entry["entry_id"],  # type: ignore[arg-type]
        )

    assert result.text == "kitchen counter cleaning standard"
    assert result.reused_frozen is False
    fake_llm_client.chat.assert_awaited_once()
    user_message = fake_llm_client.chat.call_args.kwargs["messages"][1]["content"]
    assert "unscented dishwashing liquid standard" in user_message


async def test_second_delivery_reuses_the_frozen_translation_verbatim_with_no_llm_call(
    migrated_engine: AsyncEngine, seeded_entry: dict[str, object], prompt_loader: PromptLoader
) -> None:
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO fkb_translation (entry_id, space_id, lang, text, state) "
                "VALUES (:entry_id, :space_id, 'en', 'kitchen counter cleaning standard', "
                "'frozen')"
            ),
            seeded_entry,
        )

        fake_llm_client = AsyncMock()

        result = await translate_with_reuse(
            fake_llm_client,
            prompt_loader,
            conn,
            space_id=seeded_entry["space_id"],  # type: ignore[arg-type]
            source_lang="zh",
            target_lang="en",
            source_text="台面清洁标准",
            entry_id=seeded_entry["entry_id"],  # type: ignore[arg-type]
        )

    assert result.text == "kitchen counter cleaning standard"
    assert result.reused_frozen is True
    fake_llm_client.chat.assert_not_called()


async def test_phrase_asset_hit_also_skips_the_llm(
    migrated_engine: AsyncEngine, prompt_loader: PromptLoader
) -> None:
    space_id = uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO phrase_asset (id, space_id, canonical_text, translations) "
                "VALUES (:id, :space_id, '辛苦了', :translations)"
            ),
            {
                "id": uuid.uuid4(),
                "space_id": space_id,
                "translations": '{"en": "thanks for your hard work"}',
            },
        )

        fake_llm_client = AsyncMock()
        result = await translate_with_reuse(
            fake_llm_client,
            prompt_loader,
            conn,
            space_id=space_id,
            source_lang="zh",
            target_lang="en",
            source_text="辛苦了",
            entry_id=None,
        )

    assert result.text == "thanks for your hard work"
    assert result.reused_frozen is True
    fake_llm_client.chat.assert_not_called()
