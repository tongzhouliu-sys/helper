"""U6 cycle summary acceptance case (DEVELOPMENT_PLAN.md E5-T01): a
seeded period drafts a structurally complete four-section summary; an
empty 认可 section triggers the supplement branch rather than fabrication;
confirmation flips status to 'confirmed'. LLM is mocked, same as every
orchestrator test without live model access.
"""

import json
import os
import uuid
from collections.abc import AsyncIterator
from datetime import date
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
from worker.channel.templates import load_template_registry
from worker.llm.client import ChatResult
from worker.tables import summary
from worker.tasks.summaries import (
    _period_ranges_for,
    confirm_summary,
    draft_cycle_summary,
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


@pytest_asyncio.fixture
async def seeded(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    helper_id = uuid.uuid4()
    episode_id = uuid.uuid4()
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
            {"id": helper_id, "space_id": space_id, "wa_id": f"wa-helper-{helper_id}"},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper_id, '2026-06-01', 'active')"
            ),
            {"id": episode_id, "space_id": space_id, "helper_id": helper_id},
        )
    return {"space_id": space_id, "owner_id": owner_id, "episode_id": episode_id}


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def registry() -> dict:
    return load_template_registry()


@pytest.fixture
def fake_wa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_template.return_value.id = "wamid.t3-1"
    return client


def _llm_returning(payload: dict) -> AsyncMock:
    client = AsyncMock()
    client.chat.return_value = ChatResult(
        text=json.dumps(payload), prompt_tokens=1, completion_tokens=1
    )
    return client


async def test_draft_cycle_summary_persists_four_sections(
    migrated_engine: AsyncEngine,
    seeded: dict,
    prompt_loader: PromptLoader,
    registry: dict,
    fake_wa_client: AsyncMock,
) -> None:
    llm = _llm_returning(
        {
            "improved": "清洁更细致",
            "recognition": "主动发现并上报了漏水",
            "in_progress": "熨烫仍在练习",
            "attention": "注意冰箱食材保质期",
            "recognition_empty": False,
        }
    )

    summary_id = await draft_cycle_summary(
        migrated_engine,
        llm,
        prompt_loader,
        fake_wa_client,
        registry,
        space_id=seeded["space_id"],
        episode_id=seeded["episode_id"],
        period_type="weekly",
        range_start=date(2026, 6, 29),
        range_end=date(2026, 7, 5),
    )

    async with migrated_engine.connect() as conn:
        row = (
            (await conn.execute(select(summary).where(summary.c.id == summary_id))).mappings().one()
        )
    assert row["status"] == "draft"
    assert row["period_type"] == "weekly"
    for key in ("improved", "recognition", "in_progress", "attention"):
        assert row["sections"][key].strip()
    assert row["sections"]["recognition_empty"] is False
    # Owner gets the T3 summary notice.
    fake_wa_client.send_template.assert_awaited_once()


async def test_empty_recognition_triggers_supplement_branch(
    migrated_engine: AsyncEngine,
    seeded: dict,
    prompt_loader: PromptLoader,
    registry: dict,
    fake_wa_client: AsyncMock,
) -> None:
    # Model leaves recognition empty and does NOT fabricate it (product §3.5).
    llm = _llm_returning(
        {
            "improved": "",
            "recognition": "",
            "in_progress": "熟悉家电操作中",
            "attention": "多沟通",
            "recognition_empty": True,
        }
    )

    summary_id = await draft_cycle_summary(
        migrated_engine,
        llm,
        prompt_loader,
        fake_wa_client,
        registry,
        space_id=seeded["space_id"],
        episode_id=seeded["episode_id"],
        period_type="monthly",
        range_start=date(2026, 6, 1),
        range_end=date(2026, 6, 30),
    )

    async with migrated_engine.connect() as conn:
        row = (
            (await conn.execute(select(summary).where(summary.c.id == summary_id))).mappings().one()
        )
    assert row["sections"]["recognition"] == ""
    assert row["sections"]["recognition_empty"] is True
    # The owner notice carries the "please supplement 认可" prompt as its
    # second template variable.
    _, kwargs = fake_wa_client.send_template.await_args
    assert any("认可" in str(p) for p in kwargs["params"][0]["parameters"])


async def test_confirm_summary_sets_status_confirmed(
    migrated_engine: AsyncEngine,
    seeded: dict,
    prompt_loader: PromptLoader,
    registry: dict,
    fake_wa_client: AsyncMock,
) -> None:
    llm = _llm_returning(
        {
            "improved": "a",
            "recognition": "b",
            "in_progress": "c",
            "attention": "d",
            "recognition_empty": False,
        }
    )
    summary_id = await draft_cycle_summary(
        migrated_engine,
        llm,
        prompt_loader,
        fake_wa_client,
        registry,
        space_id=seeded["space_id"],
        episode_id=seeded["episode_id"],
        period_type="weekly",
        range_start=date(2026, 6, 29),
        range_end=date(2026, 7, 5),
    )

    await confirm_summary(migrated_engine, summary_id=summary_id)

    async with migrated_engine.connect() as conn:
        row = (
            (await conn.execute(select(summary).where(summary.c.id == summary_id))).mappings().one()
        )
    assert row["status"] == "confirmed"


def test_period_ranges_weekly_on_sunday() -> None:
    due = _period_ranges_for(date(2026, 7, 5))  # a Sunday
    assert ("weekly", date(2026, 6, 29), date(2026, 7, 5)) in due


def test_period_ranges_monthly_on_month_end() -> None:
    due = _period_ranges_for(date(2026, 7, 31))
    assert ("monthly", date(2026, 7, 1), date(2026, 7, 31)) in due


def test_period_ranges_empty_on_ordinary_day() -> None:
    assert _period_ranges_for(date(2026, 7, 8)) == []  # a Wednesday, not month-end
