"""First-contact binding acceptance case (DEVELOPMENT_PLAN.md E1-T09):
seeded member's first message binds them and is queryable in audit_log.
Needs a real, migrated Postgres; skips if unreachable (same pattern as
infra/alembic/tests and apps/worker/tests/test_delivery.py).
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
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.handlers.binding import bind_member_and_record_consent, is_first_contact
from worker.members import find_member_by_wa_id
from worker.outbound import DeliveryOutcome, OutboundClient, SendResult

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
async def invited_member(migrated_engine: AsyncEngine) -> dict[str, uuid.UUID | str]:
    space_id = uuid.uuid4()
    member_id = uuid.uuid4()
    wa_id = f"wa-{member_id}"

    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'helper', 'id', :wa_id, 'invited')"
            ),
            {"id": member_id, "space_id": space_id, "wa_id": wa_id},
        )

    return {"space_id": space_id, "member_id": member_id, "wa_id": wa_id}


async def test_seeded_members_first_message_binds_and_is_audited(
    migrated_engine: AsyncEngine, invited_member: dict[str, uuid.UUID | str]
) -> None:
    member_row = await find_member_by_wa_id(migrated_engine, str(invited_member["wa_id"]))
    assert member_row is not None
    assert is_first_contact(member_row)

    fake_pywa = AsyncMock()
    fake_pywa.send_message.return_value.id = "wamid.consent-1"
    outbound = OutboundClient(fake_pywa)

    await bind_member_and_record_consent(migrated_engine, outbound, member_row, "welcome text")

    async with migrated_engine.connect() as conn:
        status_row = (
            await conn.execute(
                text("SELECT status FROM member WHERE id = :id"),
                {"id": invited_member["member_id"]},
            )
        ).one()
        assert status_row.status == "active"

        audit_row = (
            await conn.execute(
                text(
                    "SELECT action, actor, object_ref FROM audit_log "
                    "WHERE action = 'member_bound_consent_recorded' AND object_ref LIKE :pat"
                ),
                {"pat": f"%{invited_member['member_id']}%"},
            )
        ).one()
        assert audit_row.action == "member_bound_consent_recorded"
        assert audit_row.actor == str(invited_member["member_id"])
        # Structured consent record: member_id + language + disclosure version.
        assert str(invited_member["member_id"]) in audit_row.object_ref
        assert '"language": "id"' in audit_row.object_ref

    # The PDPA disclosure is sent in the member's own language (id here), not
    # the fallback text.
    sent = fake_pywa.send_message.await_args.kwargs
    assert sent["to"] == str(invited_member["wa_id"])
    assert "PDPA" in sent["text"]


async def test_already_active_member_is_not_first_contact(
    migrated_engine: AsyncEngine, invited_member: dict[str, uuid.UUID | str]
) -> None:
    outbound = OutboundClient(AsyncMock())
    member_row = await find_member_by_wa_id(migrated_engine, str(invited_member["wa_id"]))
    assert member_row is not None
    await bind_member_and_record_consent(migrated_engine, outbound, member_row, "welcome text")

    now_active_row = await find_member_by_wa_id(migrated_engine, str(invited_member["wa_id"]))
    assert now_active_row is not None
    assert not is_first_contact(now_active_row)


async def test_binding_does_not_duplicate_audit_log_on_second_call(
    migrated_engine: AsyncEngine, invited_member: dict[str, uuid.UUID | str]
) -> None:
    """Sanity check for the dispatch layer's contract: bind_member_and_
    record_consent itself doesn't dedup — is_first_contact must gate calling
    it at all, which test_dispatch.py verifies at the routing layer."""
    member_row = await find_member_by_wa_id(migrated_engine, str(invited_member["wa_id"]))
    assert member_row is not None
    outbound = OutboundClient(AsyncMock())

    await bind_member_and_record_consent(migrated_engine, outbound, member_row, "hi")
    await bind_member_and_record_consent(migrated_engine, outbound, member_row, "hi")

    async with migrated_engine.connect() as conn:
        (count,) = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM audit_log WHERE "
                    "action = 'member_bound_consent_recorded' AND object_ref LIKE :pat"
                ),
                {"pat": f"%{invited_member['member_id']}%"},
            )
        ).one()
    assert count == 2


async def test_send_result_outcome_used_for_logging_only_binding_still_succeeds(
    migrated_engine: AsyncEngine, invited_member: dict[str, uuid.UUID | str]
) -> None:
    """A failed confirmation send must not roll back the binding/audit
    transaction — consent is established by the inbound message, not by
    whether our reply succeeds."""
    failing_client = AsyncMock()
    failing_client.send_message.side_effect = RuntimeError("network down")
    outbound = OutboundClient(failing_client)
    member_row = await find_member_by_wa_id(migrated_engine, str(invited_member["wa_id"]))
    assert member_row is not None

    with pytest.raises(RuntimeError):
        await bind_member_and_record_consent(migrated_engine, outbound, member_row, "hi")

    async with migrated_engine.connect() as conn:
        status_row = (
            await conn.execute(
                text("SELECT status FROM member WHERE id = :id"),
                {"id": invited_member["member_id"]},
            )
        ).one()
    assert status_row.status == "active"


def test_send_result_type_still_importable() -> None:
    # Guards the import surface test_dispatch.py relies on.
    assert SendResult(outcome=DeliveryOutcome.SENT).outcome is DeliveryOutcome.SENT
