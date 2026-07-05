"""record_delivery() against a real, migrated Postgres — the "发送结果写入
message_delivery" acceptance case. Skips if no database is reachable
(same pattern as infra/alembic/tests), rather than failing.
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
from worker.delivery import record_delivery
from worker.outbound import DeliveryOutcome, SendResult

ALEMBIC_INI = Path(__file__).resolve().parents[3] / "infra" / "alembic" / "alembic.ini"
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
async def seeded_event(migrated_engine: AsyncEngine) -> dict[str, uuid.UUID]:
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    episode_id = uuid.uuid4()
    event_id = uuid.uuid4()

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
            {"id": owner_id, "space_id": space_id, "wa_id": f"wa-{owner_id}"},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper_id, '2026-01-01', 'active')"
            ),
            {"id": episode_id, "space_id": space_id, "helper_id": owner_id},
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

    return {"space_id": space_id, "event_id": event_id}


async def test_record_delivery_writes_a_row(
    migrated_engine: AsyncEngine, seeded_event: dict[str, uuid.UUID]
) -> None:
    result = SendResult(outcome=DeliveryOutcome.SENT, wa_message_id="wamid.xyz")

    delivery_id = await record_delivery(
        migrated_engine,
        space_id=seeded_event["space_id"],
        event_id=seeded_event["event_id"],
        result=result,
    )

    async with migrated_engine.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT status, wa_message_id, channel FROM message_delivery WHERE id = :id"),
                {"id": delivery_id},
            )
        ).one()

    assert row.status == "sent"
    assert row.wa_message_id == "wamid.xyz"
    assert row.channel == "whatsapp"


async def test_record_delivery_maps_failed_outcomes_to_failed_status(
    migrated_engine: AsyncEngine, seeded_event: dict[str, uuid.UUID]
) -> None:
    result = SendResult(outcome=DeliveryOutcome.FAILED_TRANSIENT, error_code=4, error_message="x")

    delivery_id = await record_delivery(
        migrated_engine,
        space_id=seeded_event["space_id"],
        event_id=seeded_event["event_id"],
        result=result,
    )

    async with migrated_engine.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT status FROM message_delivery WHERE id = :id"), {"id": delivery_id}
            )
        ).one()

    assert row.status == "failed"
