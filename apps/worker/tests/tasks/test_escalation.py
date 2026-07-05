"""Unread escalation (DEVELOPMENT_PLAN.md E7-T10): register / cancel /
trigger, QW2 deadlines, and the two-channel message_delivery record."""

import os
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock

import fakeredis
import psycopg
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from schemas.enums import Level
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.channel.templates import load_template_registry
from worker.tasks.escalation import (
    RUN_ESCALATION_JOB,
    escalation_timeout_seconds,
    register_unread_escalation,
    run_unread_escalation,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


# --- QW2 deadlines (no DB) --------------------------------------------------


def test_safety_redline_is_forced_15min_and_unconfigurable() -> None:
    # even if the space tries to configure something else, redline is 15 min.
    assert (
        escalation_timeout_seconds(Level.SAFETY_REDLINE, {"unread_escalation_seconds": 99}) == 900
    )
    assert escalation_timeout_seconds("safety_redline", None) == 900


def test_other_levels_default_60min_configurable_or_disabled() -> None:
    assert escalation_timeout_seconds(Level.HARD_STANDARD, None) == 3600
    assert escalation_timeout_seconds("preference", {"unread_escalation_seconds": 120}) == 120
    # ≤0 disables escalation for non-redline levels.
    assert escalation_timeout_seconds("preference", {"unread_escalation_seconds": 0}) is None


# --- register / cancel (fakeredis) ------------------------------------------


@pytest.fixture
def arq_redis() -> AsyncMock:
    redis = fakeredis.FakeAsyncRedis()
    stub = AsyncMock(wraps=redis)
    stub.enqueue_job = AsyncMock()
    # keep set/exists/delete real via the fakeredis instance
    stub.set = redis.set
    stub.exists = redis.exists
    stub.delete = redis.delete
    return stub


async def test_register_sets_flag_and_enqueues_deferred_job(arq_redis: AsyncMock) -> None:
    registered = await register_unread_escalation(
        arq_redis,
        event_id="e1",
        member_id="m1",
        wa_id="wa-1",
        language="en",
        text_body="clean the kitchen",
        space_id=str(uuid.uuid4()),
        level="hard_standard",
        space_config={"unread_escalation_seconds": 1800},
    )
    assert registered is True
    assert await arq_redis.exists("unread_escalation:e1:m1")
    args, kwargs = arq_redis.enqueue_job.call_args
    assert args[0] == RUN_ESCALATION_JOB
    assert kwargs["_defer_by"] == 1800


async def test_register_is_skipped_when_disabled(arq_redis: AsyncMock) -> None:
    registered = await register_unread_escalation(
        arq_redis,
        event_id="e1",
        member_id="m1",
        wa_id="wa-1",
        language="en",
        text_body="x",
        space_id=str(uuid.uuid4()),
        level="preference",
        space_config={"unread_escalation_seconds": 0},
    )
    assert registered is False
    arq_redis.enqueue_job.assert_not_called()


# --- trigger (DB-backed) ----------------------------------------------------


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    try:
        with psycopg.connect(
            url.replace("postgresql+psycopg://", "postgresql://"), connect_timeout=2
        ):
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


async def _seed_web_delivered_event(engine: AsyncEngine) -> tuple[uuid.UUID, uuid.UUID]:
    space_id, owner_id, ep_id, event_id = (uuid.uuid4() for _ in range(4))
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'owner', 'zh', :wa, 'active')"
            ),
            {"id": owner_id, "space_id": space_id, "wa": f"wa-{owner_id}"},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper, '2026-01-01', 'active')"
            ),
            {"id": ep_id, "space_id": space_id, "helper": owner_id},
        )
        await conn.execute(
            text(
                "INSERT INTO communication_event (id, space_id, episode_id, thread_id, event_type, "
                " initiator_id, visibility, related_entries, state, delivered_at) "
                "VALUES (:id, :space_id, :ep, :tid, 'issue_request', :owner, 'both', "
                " ARRAY[]::uuid[], 'delivered', now())"
            ),
            {
                "id": event_id,
                "space_id": space_id,
                "ep": ep_id,
                "tid": uuid.uuid4(),
                "owner": owner_id,
            },
        )
        # web delivery already recorded at deliver() time (E7-T06).
        await conn.execute(
            text(
                "INSERT INTO message_delivery (id, space_id, event_id, channel, status) "
                "VALUES (:id, :space_id, :event, 'web', 'sent')"
            ),
            {"id": uuid.uuid4(), "space_id": space_id, "event": event_id},
        )
    return space_id, event_id


def _ctx(engine: AsyncEngine, redis: fakeredis.FakeAsyncRedis) -> dict:  # type: ignore[type-arg]
    wa_client = AsyncMock()
    wa_client.send_template.return_value.id = "wamid.t1-补达"
    return {
        "redis": redis,
        "wa_client": wa_client,
        "template_registry": load_template_registry(),
        "db_engine": engine,
    }


async def test_trigger_when_unread_sends_t1_and_records_whatsapp(
    migrated_engine: AsyncEngine,
) -> None:
    space_id, event_id = await _seed_web_delivered_event(migrated_engine)
    redis = fakeredis.FakeAsyncRedis()
    await redis.set(f"unread_escalation:{event_id}:m1", "pending")
    ctx = _ctx(migrated_engine, redis)

    await run_unread_escalation(
        ctx,
        event_id=str(event_id),
        member_id="m1",
        wa_id="wa-1",
        language="en",
        text_body="clean the kitchen",
        space_id=str(space_id),
    )

    ctx["wa_client"].send_template.assert_awaited_once()
    async with migrated_engine.connect() as conn:
        channels = {
            row[0]
            for row in (
                await conn.execute(
                    text("SELECT channel FROM message_delivery WHERE event_id = :id"),
                    {"id": event_id},
                )
            ).all()
        }
    # both channels recorded for the event (web at deliver, whatsapp at补达).
    assert channels == {"web", "whatsapp"}
    # flag consumed.
    assert not await redis.exists(f"unread_escalation:{event_id}:m1")


async def test_trigger_when_already_read_sends_nothing(
    migrated_engine: AsyncEngine,
) -> None:
    space_id, event_id = await _seed_web_delivered_event(migrated_engine)
    redis = fakeredis.FakeAsyncRedis()  # no flag set → treated as read/cancelled
    ctx = _ctx(migrated_engine, redis)

    await run_unread_escalation(
        ctx,
        event_id=str(event_id),
        member_id="m1",
        wa_id="wa-1",
        language="en",
        text_body="x",
        space_id=str(space_id),
    )

    ctx["wa_client"].send_template.assert_not_called()
    async with migrated_engine.connect() as conn:
        channels = {
            row[0]
            for row in (
                await conn.execute(
                    text("SELECT channel FROM message_delivery WHERE event_id = :id"),
                    {"id": event_id},
                )
            ).all()
        }
    assert channels == {"web"}  # no whatsapp补达
