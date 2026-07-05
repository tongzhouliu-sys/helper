"""F1 text-flow E2E (DEVELOPMENT_PLAN.md E2-T09): fixture-replay of the
closed loop across every piece built in E2-T01..E2-T08 — inbound text
(§4.4 parsing) -> U1 context assembly -> U2 draft -> confirm buttons ->
token gate -> deliver() -> event delivered to the helper in the target
language — plus G4 "cancel leaves no trace" and the event_content
append-only guarantee (§3.4-G2/G4).

This directory has no production code of its own (DEVELOPMENT_PLAN.md
E2-T09's 涉及目录 is tests/e2e/ only): there is no dispatch-handler wiring
yet that calls U1/U2/deliver() in sequence for a live message, and
wiring that up isn't this task's job. This test plays that connecting
role instead, calling the exact functions across apps/api and
apps/worker that such wiring will eventually call, in the order §6 F1
specifies, against a real migrated Postgres. Skips if no Postgres is
reachable (same pattern as apps/worker/tests/test_delivery.py).
"""

import json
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
from api.channel.callback import CALLBACK_CANCEL, CALLBACK_SEND, handle_draft_callback
from api.channel.parsing import extract_envelopes
from api.state.drafts import DraftStore as ApiDraftStore
from api.state.session import SessionStateMachine as ApiSessionStateMachine
from prompts import PromptLoader
from schemas.enums import EventType
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.deliver.deliver import deliver
from worker.llm.client import ChatResult
from worker.orchestrator.context import assemble_context
from worker.orchestrator.delivery import DRAFT_CONFIRM_BUTTONS, send_draft_for_confirmation
from worker.orchestrator.draft import generate_draft
from worker.outbound import OutboundClient
from worker.state.drafts import DraftStore as WorkerDraftStore

REPO_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
FIXTURES = Path(__file__).parent / "fixtures"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"
TOKEN_SECRET = "e2e-test-token-secret"
TRANSLATED_TEXT = "The kitchen counter still has oil residue, please handle it"


def _psycopg_dsn(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://")


def _draft_json(source_text: str) -> str:
    return json.dumps(
        {
            "draft_id": "e2e-draft",
            "event_type": "issue_request",
            "source_lang": "zh",
            "target_lang": "en",
            "source_text": source_text,
            "target_text": "(same-call preview, never read by deliver())",
            "referenced_entries": [],
            "level": "hard_standard",
            "confirm_strength": "option",
            "tone_flags": [],
            "reused_frozen_translation": False,
        }
    )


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
async def seeded_space(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    helper_id = uuid.uuid4()
    episode_id = uuid.uuid4()
    owner_wa_id = f"wa-owner-{owner_id}"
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
            {"id": owner_id, "space_id": space_id, "wa_id": owner_wa_id},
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

    return {
        "space_id": space_id,
        "owner_id": owner_id,
        "helper_id": helper_id,
        "episode_id": episode_id,
        "owner_wa_id": owner_wa_id,
        "helper_wa_id": helper_wa_id,
    }


@pytest.fixture
def redis_draft() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


@pytest.fixture
def redis_main() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


@pytest.fixture
def api_draft_store(redis_draft: fakeredis.FakeAsyncRedis) -> ApiDraftStore:
    return ApiDraftStore(redis_draft)


@pytest.fixture
def worker_draft_store(redis_draft: fakeredis.FakeAsyncRedis) -> WorkerDraftStore:
    return WorkerDraftStore(redis_draft)


@pytest.fixture
def session(redis_main: fakeredis.FakeAsyncRedis) -> ApiSessionStateMachine:
    return ApiSessionStateMachine(redis_main)


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_pywa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_message.return_value.id = "wamid.e2e-1"
    return client


@pytest.fixture
def outbound(fake_pywa_client: AsyncMock) -> OutboundClient:
    return OutboundClient(fake_pywa_client)


def _load_inbound_envelope(owner_wa_id: str) -> str:
    raw = (FIXTURES / "f1_inbound_text.json").read_text(encoding="utf-8")
    payload = json.loads(raw.replace("{{OWNER_WA_ID}}", owner_wa_id))
    envelopes = extract_envelopes(payload)
    assert len(envelopes) == 1
    envelope = envelopes[0]
    assert envelope.text is not None
    return envelope.text


async def _run_f1_up_to_confirmation(
    *,
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    worker_draft_store: WorkerDraftStore,
    session: ApiSessionStateMachine,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    fake_pywa_client: AsyncMock,
) -> tuple[str, str, uuid.UUID]:
    """§6 F1 steps 1-6: fixture-replayed inbound text -> U1 context -> U2
    draft -> saved to the draft store -> sent back with the confirm/
    modify/cancel buttons. Returns (member_id, draft_id, thread_id) for
    the caller to drive the confirm/cancel step with.
    """
    inbound_text = _load_inbound_envelope(str(seeded_space["owner_wa_id"]))
    member_id = str(seeded_space["owner_id"])
    draft_id = str(uuid.uuid4())
    thread_id = uuid.uuid4()

    fake_llm_client = AsyncMock()
    fake_llm_client.chat.side_effect = [
        ChatResult(text=inbound_text, prompt_tokens=1, completion_tokens=1),
        ChatResult(text=_draft_json(inbound_text), prompt_tokens=1, completion_tokens=1),
    ]

    context = await assemble_context(
        migrated_engine,
        fake_llm_client,
        prompt_loader,
        space_id=seeded_space["space_id"],  # type: ignore[arg-type]
        thread_id=thread_id,
        speaker_role="owner",
        source_lang="zh",
        source_text=inbound_text,
        canonical_language="zh",
        target_language="en",
    )
    generation = await generate_draft(
        fake_llm_client,
        prompt_loader,
        context,
        event_type=EventType.ISSUE_REQUEST,
        speaker_role="owner",
        source_lang="zh",
        source_text=inbound_text,
        target_lang="en",
        space_id=str(seeded_space["space_id"]),
    )
    assert generation.success is True
    assert generation.draft is not None

    await session.begin_draft(member_id, draft_id)
    await worker_draft_store.save(
        member_id,
        draft_id,
        {
            "space_id": str(seeded_space["space_id"]),
            "thread_id": str(thread_id),
            "draft": generation.draft.model_dump(mode="json"),
        },
    )

    send_result = await send_draft_for_confirmation(
        outbound, str(seeded_space["owner_wa_id"]), generation
    )
    assert send_result.wa_message_id == "wamid.e2e-1"
    sent_buttons = fake_pywa_client.send_message.call_args.kwargs["buttons"]
    assert [(b.callback_data, b.title) for b in sent_buttons] == DRAFT_CONFIRM_BUTTONS

    return member_id, draft_id, thread_id


async def test_f1_text_flow_send_path_delivers_event_in_target_language(
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    worker_draft_store: WorkerDraftStore,
    api_draft_store: ApiDraftStore,
    session: ApiSessionStateMachine,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    fake_pywa_client: AsyncMock,
) -> None:
    member_id, draft_id, thread_id = await _run_f1_up_to_confirmation(
        migrated_engine=migrated_engine,
        seeded_space=seeded_space,
        worker_draft_store=worker_draft_store,
        session=session,
        prompt_loader=prompt_loader,
        outbound=outbound,
        fake_pywa_client=fake_pywa_client,
    )

    # 7c: "发送" — api's real callback handler issues the send-gate token
    # and (in production) enqueues the worker's deliver job; here the arq
    # pool is a stub and the test itself carries the captured args over to
    # deliver(), since wiring the real queue is not this task's directory.
    arq_pool = AsyncMock()
    callback_result = await handle_draft_callback(
        callback_id=CALLBACK_SEND,
        member_id=member_id,
        space_id=seeded_space["space_id"],  # type: ignore[arg-type]
        wa_id=str(seeded_space["owner_wa_id"]),
        draft_store=api_draft_store,
        session=session,
        db_engine=migrated_engine,
        arq_pool=arq_pool,
        token_secret=TOKEN_SECRET,
    )
    assert callback_result["action"] == "send_enqueued"
    assert arq_pool.enqueue_job.await_args.args == ("deliver",)
    enqueue_kwargs = arq_pool.enqueue_job.await_args.kwargs

    # deliver-time translation is a fresh LLM call, distinct from the ones
    # used to draft it (§5.7: U3 always re-translates at delivery time).
    deliver_llm_client = AsyncMock()
    deliver_llm_client.chat.return_value = ChatResult(
        text=TRANSLATED_TEXT, prompt_tokens=1, completion_tokens=1
    )

    result = await deliver(
        draft_id=enqueue_kwargs["draft_id"],
        member_id=enqueue_kwargs["member_id"],
        confirmation_token=enqueue_kwargs["confirmation_token"],
        token_secret=TOKEN_SECRET,
        engine=migrated_engine,
        draft_store=worker_draft_store,
        llm_client=deliver_llm_client,
        prompt_loader=prompt_loader,
        outbound=outbound,
    )

    assert result.target_text == TRANSLATED_TEXT
    # The helper receives the *translated* text, not the owner-language
    # draft the confirm buttons were shown with.
    assert fake_pywa_client.send_message.call_args.kwargs["to"] == seeded_space["helper_wa_id"]
    assert fake_pywa_client.send_message.call_args.kwargs["text"] == TRANSLATED_TEXT

    async with migrated_engine.connect() as conn:
        event_row = (
            (
                await conn.execute(
                    text("SELECT state, thread_id FROM communication_event WHERE id = :id"),
                    {"id": result.event_id},
                )
            )
            .mappings()
            .one()
        )
        content_row = (
            (
                await conn.execute(
                    text("SELECT translations FROM event_content WHERE event_id = :id"),
                    {"id": result.event_id},
                )
            )
            .mappings()
            .one()
        )
    assert event_row["state"] == "delivered"
    assert event_row["thread_id"] == thread_id
    assert content_row["translations"] == {"en": TRANSLATED_TEXT}

    # Draft is gone once delivered.
    assert await worker_draft_store.get(member_id, draft_id) is None

    # --- append-only (G2/G4): delivered content can never be rewritten ---
    with pytest.raises(DBAPIError, match="delivered records are immutable"):
        async with migrated_engine.begin() as conn:
            await conn.execute(
                text("UPDATE event_content SET source_text = 'tampered' WHERE event_id = :id"),
                {"id": result.event_id},
            )


async def test_f1_cancel_leaves_no_trace(
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    worker_draft_store: WorkerDraftStore,
    api_draft_store: ApiDraftStore,
    session: ApiSessionStateMachine,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    fake_pywa_client: AsyncMock,
) -> None:
    member_id, draft_id, _thread_id = await _run_f1_up_to_confirmation(
        migrated_engine=migrated_engine,
        seeded_space=seeded_space,
        worker_draft_store=worker_draft_store,
        session=session,
        prompt_loader=prompt_loader,
        outbound=outbound,
        fake_pywa_client=fake_pywa_client,
    )

    result = await handle_draft_callback(
        callback_id=CALLBACK_CANCEL,
        member_id=member_id,
        space_id=seeded_space["space_id"],  # type: ignore[arg-type]
        wa_id=str(seeded_space["owner_wa_id"]),
        draft_store=api_draft_store,
        session=session,
        db_engine=migrated_engine,
        arq_pool=AsyncMock(),
        token_secret=TOKEN_SECRET,
    )
    assert result == {"action": "cancelled", "draft_id": draft_id}

    # Redis: no key left, in either process's view of the shared keyspace.
    assert await worker_draft_store.get(member_id, draft_id) is None
    assert await api_draft_store.get(member_id, draft_id) is None
    snapshot = await session.get_state(member_id)
    assert snapshot.state.value == "idle"

    # Postgres: a cancelled draft never reaches deliver(), so this space
    # has no communication_event row and no audit_log entry leaking any of
    # the draft's content (cancel's only side effect is the Redis DEL
    # above; unlike the send branch, it writes no audit_log row at all).
    async with migrated_engine.connect() as conn:
        event_count = (
            await conn.execute(
                text("SELECT count(*) FROM communication_event WHERE space_id = :space_id"),
                {"space_id": seeded_space["space_id"]},
            )
        ).scalar_one()
        audit_count = (
            await conn.execute(
                text("SELECT count(*) FROM audit_log WHERE space_id = :space_id"),
                {"space_id": seeded_space["space_id"]},
            )
        ).scalar_one()
    assert event_count == 0
    assert audit_count == 0
