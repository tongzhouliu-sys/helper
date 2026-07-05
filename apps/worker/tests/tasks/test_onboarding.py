"""F5 onboarding pack acceptance case (DEVELOPMENT_PLAN.md E5-T03): a new
episode initializes every published entry to consensus 'uninformed',
day-push advances them to 'informed' with a confirmation task, and once
the helper confirms all, progress reads 'understood' for every entry. The
printable pack renders where WeasyPrint's native libs exist. LLM/WA are
stubbed, same posture as every orchestrator test.
"""

import json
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
from worker.llm.client import ChatResult
from worker.tables import consensus_state, onboarding_plan
from worker.tasks.onboarding import (
    build_onboarding_html,
    create_onboarding_plan,
    onboarding_progress,
    push_onboarding_day,
    render_onboarding_pdf,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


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
async def seeded(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id, owner_id, helper_id, episode_id = (uuid.uuid4() for _ in range(4))
    # four published entries: one redline (day 0), one hard (day 1), two
    # preferences (progressive days 7, 8).
    entries = [
        (uuid.uuid4(), "l2_standard", "safety_redline", "使用炉灶时不得离开"),
        (uuid.uuid4(), "l2_standard", "hard_standard", "台面禁止使用钢丝球"),
        (uuid.uuid4(), "l1_fact", "preference", "家中成员对海鲜过敏"),
        (uuid.uuid4(), "l2_standard", "preference", "榴莲不得带入房屋"),
    ]
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space (id, canonical_language, language_set) "
                "VALUES (:id, 'zh', ARRAY['zh','en'])"
            ),
            {"id": space_id},
        )
        for mid, role, lang in ((owner_id, "owner", "zh"), (helper_id, "helper", "en")):
            await conn.execute(
                text(
                    "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                    "VALUES (:id, :space_id, :role, :lang, :wa_id, 'active')"
                ),
                {"id": mid, "space_id": space_id, "role": role, "lang": lang, "wa_id": f"wa-{mid}"},
            )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper_id, '2026-06-01', 'active')"
            ),
            {"id": episode_id, "space_id": space_id, "helper_id": helper_id},
        )
        for eid, layer, level, ctext in entries:
            await conn.execute(
                text(
                    "INSERT INTO fkb_entry (id, space_id, layer, level, canonical_text, reason, "
                    "source, version, status) VALUES (:id, :space_id, :layer, :level, :ctext, "
                    "'r', 'manual_entry', 1, 'published')"
                ),
                {
                    "id": eid,
                    "space_id": space_id,
                    "layer": layer,
                    "level": level,
                    "ctext": ctext,
                },
            )
    return {
        "space_id": space_id,
        "episode_id": episode_id,
        "helper_id": helper_id,
        "entries": entries,
    }


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def stub_wa() -> AsyncMock:
    client = AsyncMock()
    client.send_message.return_value.id = "wamid.x"
    return client


@pytest.fixture
def stub_llm() -> AsyncMock:
    client = AsyncMock()
    scenario = {
        "question": "Q?",
        "options": [{"id": "a", "title": "right"}, {"id": "b", "title": "wrong"}],
        "correct_option_id": "a",
    }
    client.chat.return_value = ChatResult(
        text=json.dumps(scenario), prompt_tokens=1, completion_tokens=1
    )
    return client


async def test_onboarding_rehearsal_uninformed_to_understood(
    migrated_engine: AsyncEngine,
    seeded: dict,
    prompt_loader: PromptLoader,
    stub_wa: AsyncMock,
    stub_llm: AsyncMock,
) -> None:
    plan_id = await create_onboarding_plan(
        migrated_engine, space_id=seeded["space_id"], episode_id=seeded["episode_id"]
    )

    # All four entries start uninformed for the helper.
    async with migrated_engine.connect() as conn:
        states = [
            r.state
            for r in await conn.execute(
                select(consensus_state.c.state).where(
                    consensus_state.c.episode_id == seeded["episode_id"]
                )
            )
        ]
        plan = (
            (await conn.execute(select(onboarding_plan).where(onboarding_plan.c.id == plan_id)))
            .mappings()
            .one()
        )
    assert states == ["uninformed"] * 4
    # Slice day_offsets: redline 0, hard 1, preferences 7 & 8.
    day_offsets = sorted(s["day_offset"] for s in plan["slices"])
    assert day_offsets == [0, 1, 7, 8]

    # Push every scheduled day; each advances uninformed -> informed.
    for day in day_offsets:
        await push_onboarding_day(
            migrated_engine,
            stub_wa,
            stub_llm,
            prompt_loader,
            plan_id=plan_id,
            day_offset=day,
        )

    async with migrated_engine.connect() as conn:
        progress = await onboarding_progress(conn, episode_id=seeded["episode_id"])
    assert progress == {"informed": 4}

    # Simulate the helper confirming each item (E3-T05 does this on real
    # confirmation; here we just assert progress aggregates 'understood').
    async with migrated_engine.begin() as conn:
        await conn.execute(
            consensus_state.update()
            .where(consensus_state.c.episode_id == seeded["episode_id"])
            .values(state="understood")
        )
        progress = await onboarding_progress(conn, episode_id=seeded["episode_id"])
    assert progress == {"understood": 4}


async def test_onboarding_print_view_builds_and_renders(seeded: dict) -> None:
    entries_by_level = {
        "safety_redline": [{"canonical_text": "使用炉灶时不得离开", "reason": "安全"}],
        "hard_standard": [{"canonical_text": "台面禁止使用钢丝球", "reason": "保护台面"}],
        "preference": [{"canonical_text": "榴莲不得带入房屋", "reason": "气味"}],
    }
    html = build_onboarding_html(entries_by_level, helper_language="en")
    assert "安全红线（第 1 天）" in html
    assert "使用炉灶时不得离开" in html
    try:
        pdf = render_onboarding_pdf(entries_by_level, helper_language="en")
    except RuntimeError as exc:
        pytest.skip(f"WeasyPrint native libs unavailable: {exc}")
    assert pdf[:4] == b"%PDF"
