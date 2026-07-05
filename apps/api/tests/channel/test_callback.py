"""Unit tests for the draft-confirmation button callback (DEVELOPMENT_PLAN.md
E2-T07 acceptance criteria): each of the three branches (cancel/modify/send)
does what it claims, and a tampered or expired ConfirmationToken always
fails verification.

The send branch's audit_log write needs a real, migrated Postgres (the
table has a hard FK to household_space); that one test skips if no
Postgres is reachable, same pattern as
apps/worker/tests/handlers/test_binding.py. The other branches touch no
SQL at all, so they run everywhere with an AsyncMock db_engine.
"""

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
from api.channel.callback import (
    CALLBACK_CANCEL,
    CALLBACK_MODIFY,
    CALLBACK_SEND,
    NoActiveDraftError,
    handle_draft_callback,
)
from api.repositories.tables import audit_log
from api.state.drafts import DraftStore
from api.state.session import SessionStateMachine
from schemas.tokens import ConfirmationToken, TokenExpiredError, TokenInvalidError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

ALEMBIC_INI = Path(__file__).resolve().parents[4] / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"
TOKEN_SECRET = "test-confirmation-token-secret"
WA_ID = "6591234567"


def _psycopg_dsn(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://")


@pytest.fixture
def redis_main() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


@pytest.fixture
def redis_draft() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


@pytest.fixture
def session(redis_main: fakeredis.FakeAsyncRedis) -> SessionStateMachine:
    return SessionStateMachine(redis_main)


@pytest.fixture
def draft_store(redis_draft: fakeredis.FakeAsyncRedis) -> DraftStore:
    return DraftStore(redis_draft)


@pytest_asyncio.fixture
async def pending_draft(session: SessionStateMachine, draft_store: DraftStore) -> dict[str, str]:
    member_id = str(uuid.uuid4())
    draft_id = str(uuid.uuid4())
    await session.begin_draft(member_id, draft_id)
    await draft_store.save(member_id, draft_id, {"source_text": "厨房台面还有油渍"})
    return {"member_id": member_id, "draft_id": draft_id}


async def test_cancel_deletes_draft_and_resets_session(
    session: SessionStateMachine, draft_store: DraftStore, pending_draft: dict[str, str]
) -> None:
    result = await handle_draft_callback(
        callback_id=CALLBACK_CANCEL,
        member_id=pending_draft["member_id"],
        space_id=uuid.uuid4(),
        wa_id=WA_ID,
        draft_store=draft_store,
        session=session,
        db_engine=AsyncMock(),
        arq_pool=AsyncMock(),
        token_secret=TOKEN_SECRET,
    )

    assert result == {"action": "cancelled", "draft_id": pending_draft["draft_id"]}
    assert await draft_store.get(pending_draft["member_id"], pending_draft["draft_id"]) is None
    snapshot = await session.get_state(pending_draft["member_id"])
    assert snapshot.state.value == "idle"
    assert snapshot.draft_id is None


async def test_modify_enqueues_regeneration_and_keeps_draft_pending(
    session: SessionStateMachine, draft_store: DraftStore, pending_draft: dict[str, str]
) -> None:
    arq_pool = AsyncMock()

    result = await handle_draft_callback(
        callback_id=CALLBACK_MODIFY,
        member_id=pending_draft["member_id"],
        space_id=uuid.uuid4(),
        wa_id=WA_ID,
        draft_store=draft_store,
        session=session,
        db_engine=AsyncMock(),
        arq_pool=arq_pool,
        token_secret=TOKEN_SECRET,
    )

    assert result == {"action": "modify_enqueued", "draft_id": pending_draft["draft_id"]}
    arq_pool.enqueue_job.assert_awaited_once_with(
        "regenerate_draft",
        member_id=pending_draft["member_id"],
        draft_id=pending_draft["draft_id"],
        wa_id=WA_ID,
    )
    # session stays DRAFT_PENDING on the same draft: there's no new input
    # yet to merge, so nothing about the draft itself changes here.
    snapshot = await session.get_state(pending_draft["member_id"])
    assert snapshot.state.value == "draft_pending"
    assert snapshot.draft_id == pending_draft["draft_id"]
    assert await draft_store.get(pending_draft["member_id"], pending_draft["draft_id"]) is not None


async def test_no_active_draft_raises(
    session: SessionStateMachine, draft_store: DraftStore
) -> None:
    with pytest.raises(NoActiveDraftError):
        await handle_draft_callback(
            callback_id=CALLBACK_CANCEL,
            member_id=str(uuid.uuid4()),
            space_id=uuid.uuid4(),
            wa_id=WA_ID,
            draft_store=draft_store,
            session=session,
            db_engine=AsyncMock(),
            arq_pool=AsyncMock(),
            token_secret=TOKEN_SECRET,
        )


async def test_unknown_callback_id_raises_value_error(
    session: SessionStateMachine, draft_store: DraftStore
) -> None:
    # covered here for completeness; router.py only ever forwards ids from
    # DRAFT_CALLBACK_IDS, so this branch is a defensive backstop.
    await session.begin_draft("member-x", "draft-x")
    with pytest.raises(ValueError, match="unknown draft callback id"):
        await handle_draft_callback(
            callback_id="not_a_real_callback",
            member_id="member-x",
            space_id=uuid.uuid4(),
            wa_id=WA_ID,
            draft_store=draft_store,
            session=session,
            db_engine=AsyncMock(),
            arq_pool=AsyncMock(),
            token_secret=TOKEN_SECRET,
        )


def test_tampered_token_fails_verification() -> None:
    token = ConfirmationToken(TOKEN_SECRET).issue("draft-1", "member-1", 300)
    last_char = token[-1]
    tampered = token[:-1] + ("0" if last_char != "0" else "1")

    with pytest.raises(TokenInvalidError):
        ConfirmationToken(TOKEN_SECRET).verify(tampered, draft_id="draft-1", member_id="member-1")


def test_expired_token_fails_verification() -> None:
    issued_at = 1_000_000
    token = ConfirmationToken(TOKEN_SECRET).issue("draft-1", "member-1", 300, now=issued_at)

    with pytest.raises(TokenExpiredError):
        ConfirmationToken(TOKEN_SECRET).verify(
            token, draft_id="draft-1", member_id="member-1", now=issued_at + 301
        )


# --- send branch: needs a real migrated Postgres (audit_log FKs to
# household_space) -----------------------------------------------------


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
async def seeded_space_id(migrated_engine: AsyncEngine) -> uuid.UUID:
    new_space_id = uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space "
                "(id, canonical_language, language_set, config, created_at, updated_at) "
                "VALUES (:id, 'zh', ARRAY['zh'], '{}'::jsonb, now(), now())"
            ),
            {"id": new_space_id},
        )
    return new_space_id


async def test_send_issues_token_enqueues_deliver_and_writes_audit_log(
    session: SessionStateMachine,
    draft_store: DraftStore,
    pending_draft: dict[str, str],
    migrated_engine: AsyncEngine,
    seeded_space_id: uuid.UUID,
) -> None:
    arq_pool = AsyncMock()

    result = await handle_draft_callback(
        callback_id=CALLBACK_SEND,
        member_id=pending_draft["member_id"],
        space_id=seeded_space_id,
        wa_id=WA_ID,
        draft_store=draft_store,
        session=session,
        db_engine=migrated_engine,
        arq_pool=arq_pool,
        token_secret=TOKEN_SECRET,
    )

    assert result == {"action": "send_enqueued", "draft_id": pending_draft["draft_id"]}
    arq_pool.enqueue_job.assert_awaited_once()
    await_args = arq_pool.enqueue_job.await_args
    assert await_args.args == ("deliver",)
    assert await_args.kwargs["draft_id"] == pending_draft["draft_id"]
    assert await_args.kwargs["member_id"] == pending_draft["member_id"]

    token = await_args.kwargs["confirmation_token"]
    claims = ConfirmationToken(TOKEN_SECRET).verify(
        token, draft_id=pending_draft["draft_id"], member_id=pending_draft["member_id"]
    )
    assert claims.draft_id == pending_draft["draft_id"]
    assert claims.member_id == pending_draft["member_id"]

    async with migrated_engine.connect() as conn:
        rows = (
            (
                await conn.execute(
                    select(audit_log).where(audit_log.c.object_ref == pending_draft["draft_id"])
                )
            )
            .mappings()
            .all()
        )
    assert len(rows) == 1
    assert rows[0]["action"] == "confirmation_token_issued"
    assert rows[0]["actor"] == pending_draft["member_id"]
    assert rows[0]["space_id"] == seeded_space_id
