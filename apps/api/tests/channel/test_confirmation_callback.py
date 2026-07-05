"""Confirmation-task response callback acceptance case (DEVELOPMENT_PLAN.md
E3-T05): task/event state advances on any reply; consensus_state only
advances to understood when the reply demonstrates correct understanding,
with the evidence event traceable via evidence_event_id.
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
from api.channel.confirmation_callback import (
    NoActiveConfirmationTaskError,
    handle_confirmation_response,
)
from api.repositories.tables import communication_event, confirmation_task, consensus_state
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

ALEMBIC_INI = Path(__file__).resolve().parents[4] / "infra" / "alembic" / "alembic.ini"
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
    event_id = uuid.uuid4()
    entry_id = uuid.uuid4()
    consensus_id = uuid.uuid4()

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
            {"id": helper_id, "space_id": space_id, "wa_id": f"wa-helper-{helper_id}"},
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
                "(id, space_id, episode_id, thread_id, event_type, initiator_id, state) "
                "VALUES (:id, :space_id, :episode_id, gen_random_uuid(), "
                "'issue_request', :initiator_id, 'delivered')"
            ),
            {
                "id": event_id,
                "space_id": space_id,
                "episode_id": episode_id,
                "initiator_id": owner_id,
            },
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
        await conn.execute(
            text(
                "INSERT INTO consensus_state "
                "(id, space_id, entry_id, helper_member_id, episode_id, state) "
                "VALUES (:id, :space_id, :entry_id, :helper_id, :episode_id, 'informed')"
            ),
            {
                "id": consensus_id,
                "space_id": space_id,
                "entry_id": entry_id,
                "helper_id": helper_id,
                "episode_id": episode_id,
            },
        )

    return {
        "space_id": space_id,
        "helper_id": helper_id,
        "event_id": event_id,
        "entry_id": entry_id,
    }


async def _insert_task(
    engine: AsyncEngine,
    seeded: dict[str, object],
    *,
    strength: str,
    payload: dict[str, object],
) -> uuid.UUID:
    task_id = uuid.uuid4()
    async with engine.begin() as conn:
        await conn.execute(
            confirmation_task.insert().values(
                id=task_id,
                space_id=seeded["space_id"],
                member_id=seeded["helper_id"],
                event_id=seeded["event_id"],
                entry_id=seeded["entry_id"],
                strength=strength,
                payload=payload,
                state="pending",
            )
        )
    return task_id


async def _fetch_event_state(engine: AsyncEngine, event_id: uuid.UUID) -> str:
    async with engine.connect() as conn:
        row = (
            await conn.execute(
                select(communication_event.c.state).where(communication_event.c.id == event_id)
            )
        ).one()
    return row.state


async def _fetch_consensus_row(engine: AsyncEngine, entry_id: uuid.UUID) -> dict[str, object]:
    async with engine.connect() as conn:
        row = (
            (
                await conn.execute(
                    select(consensus_state).where(consensus_state.c.entry_id == entry_id)
                )
            )
            .mappings()
            .one()
        )
    return dict(row)


async def _fetch_task_row(engine: AsyncEngine, task_id: uuid.UUID) -> dict[str, object]:
    async with engine.connect() as conn:
        row = (
            (await conn.execute(select(confirmation_task).where(confirmation_task.c.id == task_id)))
            .mappings()
            .one()
        )
    return dict(row)


async def test_option_understood_advances_event_and_consensus_state(
    migrated_engine: AsyncEngine, seeded: dict[str, object]
) -> None:
    task_id = await _insert_task(
        migrated_engine,
        seeded,
        strength="option",
        payload={"type": "option", "buttons": []},
    )

    result = await handle_confirmation_response(
        member_id=str(seeded["helper_id"]),
        response_id="confirm_understood",
        db_engine=migrated_engine,
    )

    assert result["understood"] is True
    assert result["event_state"] == "understood"

    task_row = await _fetch_task_row(migrated_engine, task_id)
    assert task_row["state"] == "completed"
    assert task_row["response"] == {"response_id": "confirm_understood"}

    assert await _fetch_event_state(migrated_engine, seeded["event_id"]) == "understood"  # type: ignore[arg-type]

    consensus_row = await _fetch_consensus_row(migrated_engine, seeded["entry_id"])  # type: ignore[arg-type]
    assert consensus_row["state"] == "understood"
    assert consensus_row["confirmed_at"] is not None
    assert consensus_row["method"] == "option"
    assert consensus_row["evidence_event_id"] == seeded["event_id"]


async def test_option_has_question_advances_event_but_not_consensus(
    migrated_engine: AsyncEngine, seeded: dict[str, object]
) -> None:
    task_id = await _insert_task(
        migrated_engine, seeded, strength="option", payload={"type": "option", "buttons": []}
    )

    result = await handle_confirmation_response(
        member_id=str(seeded["helper_id"]),
        response_id="confirm_question",
        db_engine=migrated_engine,
    )

    assert result["understood"] is False
    assert result["event_state"] == "responded"

    task_row = await _fetch_task_row(migrated_engine, task_id)
    assert task_row["state"] == "needs_followup"
    assert await _fetch_event_state(migrated_engine, seeded["event_id"]) == "responded"  # type: ignore[arg-type]

    consensus_row = await _fetch_consensus_row(migrated_engine, seeded["entry_id"])  # type: ignore[arg-type]
    assert consensus_row["state"] == "informed"
    assert consensus_row["confirmed_at"] is None


async def test_scenario_correct_answer_advances_consensus_with_traceable_evidence(
    migrated_engine: AsyncEngine, seeded: dict[str, object]
) -> None:
    await _insert_task(
        migrated_engine,
        seeded,
        strength="scenario",
        payload={
            "type": "scenario",
            "question": "台面上有油渍，你会怎么做？",
            "options": [{"id": "a", "title": "按标准擦拭"}, {"id": "b", "title": "不处理"}],
            "correct_option_id": "a",
        },
    )

    result = await handle_confirmation_response(
        member_id=str(seeded["helper_id"]), response_id="a", db_engine=migrated_engine
    )

    assert result["understood"] is True
    consensus_row = await _fetch_consensus_row(migrated_engine, seeded["entry_id"])  # type: ignore[arg-type]
    assert consensus_row["state"] == "understood"
    assert consensus_row["method"] == "scenario"
    # the evidence event is the one this task was raised against — traceable.
    assert consensus_row["evidence_event_id"] == seeded["event_id"]


async def test_scenario_wrong_answer_does_not_advance_consensus(
    migrated_engine: AsyncEngine, seeded: dict[str, object]
) -> None:
    await _insert_task(
        migrated_engine,
        seeded,
        strength="scenario",
        payload={
            "type": "scenario",
            "question": "台面上有油渍，你会怎么做？",
            "options": [{"id": "a", "title": "按标准擦拭"}, {"id": "b", "title": "不处理"}],
            "correct_option_id": "a",
        },
    )

    result = await handle_confirmation_response(
        member_id=str(seeded["helper_id"]), response_id="b", db_engine=migrated_engine
    )

    assert result["understood"] is False
    consensus_row = await _fetch_consensus_row(migrated_engine, seeded["entry_id"])  # type: ignore[arg-type]
    assert consensus_row["state"] == "informed"


async def test_no_pending_task_raises(
    migrated_engine: AsyncEngine, seeded: dict[str, object]
) -> None:
    with pytest.raises(NoActiveConfirmationTaskError):
        await handle_confirmation_response(
            member_id=str(seeded["helper_id"]),
            response_id="confirm_understood",
            db_engine=migrated_engine,
        )
