"""U4 confirmation task acceptance case (DEVELOPMENT_PLAN.md E3-T04): all
three strengths can be built and dispatched, and safety-redline entries
get a single-select scenario question.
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
from pywa.types import SectionList
from schemas.enums import ConfirmStrength, Level
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.llm.client import ChatResult
from worker.orchestrator.confirmation import (
    MAX_SCENARIO_OPTIONS,
    OPTION_BUTTONS,
    ConfirmationDispatchResult,
    build_and_dispatch_confirmation_task,
    build_option_payload,
    build_read_receipt_payload,
    strength_for_level,
)
from worker.tables import confirmation_task

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


def _psycopg_dsn(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://")


# --- pure logic: level <-> strength, fixed payload shapes ------------------


def test_strength_for_level_matches_product_3_3_table() -> None:
    assert strength_for_level(Level.SAFETY_REDLINE) is ConfirmStrength.SCENARIO
    assert strength_for_level(Level.HARD_STANDARD) is ConfirmStrength.OPTION
    assert strength_for_level(Level.PREFERENCE) is ConfirmStrength.READ_RECEIPT
    assert strength_for_level(None) is ConfirmStrength.READ_RECEIPT


def test_build_read_receipt_payload_shape() -> None:
    assert build_read_receipt_payload() == {"type": "read_receipt"}


def test_build_option_payload_has_the_two_fixed_buttons() -> None:
    payload = build_option_payload()
    assert payload["type"] == "option"
    assert payload["buttons"] == OPTION_BUTTONS
    assert {b["id"] for b in payload["buttons"]} == {"confirm_understood", "confirm_question"}


def test_max_scenario_options_matches_whatsapp_list_cap() -> None:
    assert MAX_SCENARIO_OPTIONS == 10


# --- DB-backed: build_and_dispatch_confirmation_task -----------------------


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
async def seeded_event(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    helper_id = uuid.uuid4()
    episode_id = uuid.uuid4()
    event_id = uuid.uuid4()
    helper_wa_id = f"wa-helper-{helper_id}"

    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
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
                "VALUES (:id, :space_id, 'helper', 'zh', :wa_id, 'active')"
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
                "INSERT INTO communication_event "
                "(id, space_id, episode_id, thread_id, event_type, initiator_id) "
                "VALUES (:id, :space_id, :episode_id, gen_random_uuid(), "
                "'issue_request', :initiator_id)"
            ),
            {
                "id": event_id,
                "space_id": space_id,
                "episode_id": episode_id,
                "initiator_id": owner_id,
            },
        )

    return {
        "space_id": space_id,
        "helper_id": helper_id,
        "helper_wa_id": helper_wa_id,
        "event_id": event_id,
    }


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_wa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_message.return_value.id = "wamid.confirm-1"
    return client


async def _fetch_task_row(engine: AsyncEngine, task_id: uuid.UUID) -> dict[str, object]:
    async with engine.connect() as conn:
        row = (
            (await conn.execute(select(confirmation_task).where(confirmation_task.c.id == task_id)))
            .mappings()
            .one()
        )
    return dict(row)


async def test_read_receipt_strength_is_persisted_with_no_extra_send(
    migrated_engine: AsyncEngine,
    seeded_event: dict[str, object],
    prompt_loader: PromptLoader,
    fake_wa_client: AsyncMock,
) -> None:
    fake_llm_client = AsyncMock()

    async with migrated_engine.begin() as conn:
        result = await build_and_dispatch_confirmation_task(
            conn,
            fake_wa_client,
            fake_llm_client,
            prompt_loader,
            space_id=seeded_event["space_id"],  # type: ignore[arg-type]
            member_id=seeded_event["helper_id"],  # type: ignore[arg-type]
            to_wa_id=seeded_event["helper_wa_id"],  # type: ignore[arg-type]
            event_id=seeded_event["event_id"],  # type: ignore[arg-type]
            entry_id=None,
            level=Level.PREFERENCE,
            canonical_text="无香型洗洁精",
            reason="家庭偏好",
            language="zh",
        )

    assert isinstance(result, ConfirmationDispatchResult)
    assert result.strength is ConfirmStrength.READ_RECEIPT
    assert result.send_result is None
    fake_wa_client.send_message.assert_not_called()
    fake_llm_client.chat.assert_not_called()

    row = await _fetch_task_row(migrated_engine, result.task_id)
    assert row["strength"] == "read_receipt"
    assert row["payload"] == {"type": "read_receipt"}
    assert row["state"] == "pending"


async def test_option_strength_sends_understood_question_buttons(
    migrated_engine: AsyncEngine,
    seeded_event: dict[str, object],
    prompt_loader: PromptLoader,
    fake_wa_client: AsyncMock,
) -> None:
    fake_llm_client = AsyncMock()

    async with migrated_engine.begin() as conn:
        result = await build_and_dispatch_confirmation_task(
            conn,
            fake_wa_client,
            fake_llm_client,
            prompt_loader,
            space_id=seeded_event["space_id"],  # type: ignore[arg-type]
            member_id=seeded_event["helper_id"],  # type: ignore[arg-type]
            to_wa_id=seeded_event["helper_wa_id"],  # type: ignore[arg-type]
            event_id=seeded_event["event_id"],  # type: ignore[arg-type]
            entry_id=None,
            level=Level.HARD_STANDARD,
            canonical_text="台面清洁标准",
            reason="卫生与租约要求",
            language="zh",
        )

    assert result.strength is ConfirmStrength.OPTION
    fake_llm_client.chat.assert_not_called()
    sent = fake_wa_client.send_message.call_args.kwargs
    assert sent["to"] == seeded_event["helper_wa_id"]
    sent_buttons = {(b.callback_data, b.title) for b in sent["buttons"]}
    assert sent_buttons == {("confirm_understood", "明白"), ("confirm_question", "有疑问")}

    row = await _fetch_task_row(migrated_engine, result.task_id)
    assert row["strength"] == "option"


async def test_safety_redline_generates_and_sends_a_scenario_list(
    migrated_engine: AsyncEngine,
    seeded_event: dict[str, object],
    prompt_loader: PromptLoader,
    fake_wa_client: AsyncMock,
) -> None:
    fake_llm_client = AsyncMock()
    fake_llm_client.chat.return_value = ChatResult(
        text=(
            '{"question": "宝宝哭闹时你正在切菜，先做什么？", '
            '"options": [{"id": "a", "title": "先查看宝宝"}, '
            '{"id": "b", "title": "先切完菜"}], '
            '"correct_option_id": "a"}'
        ),
        prompt_tokens=1,
        completion_tokens=1,
    )

    async with migrated_engine.begin() as conn:
        result = await build_and_dispatch_confirmation_task(
            conn,
            fake_wa_client,
            fake_llm_client,
            prompt_loader,
            space_id=seeded_event["space_id"],  # type: ignore[arg-type]
            member_id=seeded_event["helper_id"],  # type: ignore[arg-type]
            to_wa_id=seeded_event["helper_wa_id"],  # type: ignore[arg-type]
            event_id=seeded_event["event_id"],  # type: ignore[arg-type]
            entry_id=None,
            level=Level.SAFETY_REDLINE,
            canonical_text="婴儿哭闹优先响应",
            reason="安全第一",
            language="zh",
        )

    assert result.strength is ConfirmStrength.SCENARIO
    fake_llm_client.chat.assert_awaited_once()

    sent = fake_wa_client.send_message.call_args.kwargs
    assert sent["text"] == "宝宝哭闹时你正在切菜，先做什么？"
    section_list = sent["buttons"]
    assert isinstance(section_list, SectionList)
    rows = section_list.sections[0].rows
    assert [(r.callback_data, r.title) for r in rows] == [
        ("a", "先查看宝宝"),
        ("b", "先切完菜"),
    ]

    row = await _fetch_task_row(migrated_engine, result.task_id)
    assert row["strength"] == "scenario"
    assert row["payload"]["correct_option_id"] == "a"
