"""Live conversation wiring integration (DEVELOPMENT_PLAN.md M5.1): drives
the *wired* dispatch handler (make_dispatch_handler → route_envelope) with
inbound text/audio against a real migrated Postgres + fakeredis + a stub
WhatsApp client, and exercises the deliver arq entrypoint. This is the
end-to-end equivalent of the Meta test-number walk-through (which needs a
live number); the plumbing under test is identical.
"""

import json
import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock

# worker.main resolves Settings at import time (WorkerSettings.redis_settings),
# so a bare collection fails when the LLM-gateway env vars are absent. Inject
# test defaults before importing the module (CI provides only DB/Redis vars).
for _key in (
    "DATABASE_URL",
    "REDIS_MAIN_URL",
    "REDIS_DRAFT_URL",
    "CONFIRMATION_TOKEN_SECRET",
    "LITELLM_API_BASE",
    "LITELLM_MASTER_KEY",
):
    os.environ.setdefault(
        _key,
        {
            "DATABASE_URL": "postgresql+psycopg://u:p@localhost/db",
            "REDIS_MAIN_URL": "redis://localhost:6379/0",
            "REDIS_DRAFT_URL": "redis://localhost:6380/0",
            "CONFIRMATION_TOKEN_SECRET": "test-confirmation-token-secret",
            "LITELLM_API_BASE": "http://localhost:4000",
            "LITELLM_MASTER_KEY": "sk-test-master-key",
        }[_key],
    )

import fakeredis  # noqa: E402
import psycopg  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from prompts import PromptLoader  # noqa: E402
from schemas.drafts import InboundMessageType, WebhookEnvelope  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine  # noqa: E402
from worker.conversation_jobs import deliver  # noqa: E402
from worker.handlers.conversation import ConversationDeps  # noqa: E402
from worker.handlers.dispatch import make_dispatch_handler  # noqa: E402
from worker.llm.client import ChatResult  # noqa: E402
from worker.main import WorkerSettings  # noqa: E402
from worker.outbound import OutboundClient  # noqa: E402
from worker.settings import Settings  # noqa: E402
from worker.speech.provider import AsrResult  # noqa: E402
from worker.speech.transcript_store import PendingTranscriptStore  # noqa: E402
from worker.state.drafts import DraftStore  # noqa: E402
from worker.state.session import SessionState, SessionStateMachine  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"
TOKEN_SECRET = "m51-token-secret"


def _draft_json(source_text: str) -> str:
    return json.dumps(
        {
            "draft_id": "m51",
            "event_type": "issue_request",
            "source_lang": "zh",
            "target_lang": "en",
            "source_text": source_text,
            "target_text": "(preview)",
            "referenced_entries": [],
            "level": "hard_standard",
            "confirm_strength": "option",
            "tone_flags": [],
            "reused_frozen_translation": False,
        }
    )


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
    owner_wa, helper_wa = f"wa-owner-{owner_id}", f"wa-helper-{helper_id}"
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space (id, canonical_language, language_set) "
                "VALUES (:id, 'zh', ARRAY['zh','en'])"
            ),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :s, 'owner', 'zh', :wa, 'active')"
            ),
            {"id": owner_id, "s": space_id, "wa": owner_wa},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :s, 'helper', 'en', :wa, 'active')"
            ),
            {"id": helper_id, "s": space_id, "wa": helper_wa},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode (id, space_id, helper_member_id, start_date, "
                "status) VALUES (:id, :s, :h, '2026-06-01', 'active')"
            ),
            {"id": episode_id, "s": space_id, "h": helper_id},
        )
    return {
        "space_id": space_id,
        "owner_id": owner_id,
        "helper_id": helper_id,
        "owner_wa": owner_wa,
        "helper_wa": helper_wa,
    }


@pytest.fixture
def settings() -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        DATABASE_URL="postgresql+psycopg://u:p@localhost/db",
        REDIS_MAIN_URL="redis://localhost:6379/0",
        REDIS_DRAFT_URL="redis://localhost:6380/0",
        META_ACCESS_TOKEN="t",
        META_PHONE_NUMBER_ID="p",
        CONFIRMATION_TOKEN_SECRET=TOKEN_SECRET,
        LITELLM_API_BASE="http://localhost:4000",
        LITELLM_MASTER_KEY="k",
    )


def _fields(envelope: WebhookEnvelope) -> dict[bytes, bytes]:
    return {b"envelope": envelope.model_dump_json().encode()}


def test_conversation_jobs_registered() -> None:
    names = {f.__name__ for f in WorkerSettings.functions}
    assert {"deliver", "regenerate_draft", "confirm_transcript", "discard_transcript"} <= names


async def test_inbound_text_generates_draft_and_send_delivers(
    migrated_engine: AsyncEngine, seeded: dict, settings: Settings
) -> None:
    redis_main = fakeredis.FakeAsyncRedis()
    redis_draft = fakeredis.FakeAsyncRedis()
    draft_store = DraftStore(redis_draft)
    session = SessionStateMachine(redis_main)

    inbound = "厨房台面还有油渍"
    gen_llm = AsyncMock()
    gen_llm.chat.side_effect = [
        ChatResult(text=inbound, prompt_tokens=1, completion_tokens=1),  # U1 (in assemble_context)
        ChatResult(text=_draft_json(inbound), prompt_tokens=1, completion_tokens=1),  # U2
    ]
    wa = AsyncMock()
    wa.send_message.return_value.id = "wamid.draft"
    outbound = OutboundClient(wa)

    deps = ConversationDeps(
        engine=migrated_engine,
        llm_client=gen_llm,
        prompt_loader=PromptLoader(),
        draft_store=draft_store,
        session=session,
        transcript_store=PendingTranscriptStore(redis_main),
        outbound=outbound,
        wa_client=wa,
        speech_provider=None,
    )

    # Drive the *wired* dispatch handler with an owner text message.
    handler = make_dispatch_handler(migrated_engine, outbound, settings, deps)
    envelope = WebhookEnvelope(
        message_id="wamid.in-1",
        wa_id=str(seeded["owner_wa"]),
        message_type=InboundMessageType.TEXT,
        received_at=datetime.now(UTC),
        text=inbound,
    )
    await handler(_fields(envelope))

    # A draft was generated, saved, session DRAFT_PENDING, and buttons sent.
    owner_id = str(seeded["owner_id"])
    snap = await session.get_state(owner_id)
    assert snap.state is SessionState.DRAFT_PENDING
    draft_id = snap.draft_id
    assert draft_id is not None
    stored = await draft_store.get(owner_id, draft_id)
    assert stored is not None and "draft" in stored
    assert wa.send_message.call_args.kwargs["buttons"]  # confirm/modify/cancel

    # "发送": run the deliver arq entrypoint (what the api enqueues), with a
    # fresh translation LLM call.
    deliver_llm = AsyncMock()
    deliver_llm.chat.return_value = ChatResult(
        text="Oil residue on the counter", prompt_tokens=1, completion_tokens=1
    )
    from schemas.tokens import ConfirmationToken

    token = ConfirmationToken(TOKEN_SECRET).issue(draft_id, owner_id, 600)
    ctx = {
        "token_secret": TOKEN_SECRET,
        "db_engine": migrated_engine,
        "draft_store": draft_store,
        "llm_client": deliver_llm,
        "prompt_loader": PromptLoader(),
        "outbound": outbound,
    }
    await deliver(ctx, draft_id=draft_id, member_id=owner_id, confirmation_token=token)

    # Helper received the translated text; event landed; draft gone.
    assert wa.send_message.call_args.kwargs["to"] == seeded["helper_wa"]
    assert wa.send_message.call_args.kwargs["text"] == "Oil residue on the counter"
    async with migrated_engine.connect() as conn:
        (n_events,) = (
            await conn.execute(
                text("SELECT count(*) FROM communication_event WHERE space_id = :s"),
                {"s": seeded["space_id"]},
            )
        ).one()
    assert n_events == 1
    assert await draft_store.get(owner_id, draft_id) is None


async def test_inbound_audio_transcribes_and_sends_confirm(
    migrated_engine: AsyncEngine, seeded: dict, settings: Settings
) -> None:
    redis_main = fakeredis.FakeAsyncRedis()
    transcript_store = PendingTranscriptStore(redis_main)

    provider = AsyncMock()
    provider.asr.return_value = AsrResult(
        text="奶粉快用完了", confidence=0.95, detected_language="zh"
    )
    wa = AsyncMock()
    wa.send_message.return_value.id = "wamid.voice"
    outbound = OutboundClient(wa)

    deps = ConversationDeps(
        engine=migrated_engine,
        llm_client=AsyncMock(),
        prompt_loader=PromptLoader(),
        draft_store=DraftStore(fakeredis.FakeAsyncRedis()),
        session=SessionStateMachine(redis_main),
        transcript_store=transcript_store,
        outbound=outbound,
        wa_client=wa,
        speech_provider=provider,
    )

    handler = make_dispatch_handler(migrated_engine, outbound, settings, deps)
    envelope = WebhookEnvelope(
        message_id="wamid.audio-1",
        wa_id=str(seeded["helper_wa"]),
        message_type=InboundMessageType.AUDIO,
        received_at=datetime.now(UTC),
        media_id="media-xyz",
    )
    await handler(_fields(envelope))

    # Transcript saved for the helper + confirm/re-record buttons sent.
    pending = await transcript_store.get(str(seeded["helper_id"]))
    assert pending is not None
    assert pending["text"] == "奶粉快用完了"
    assert pending["target_lang"] == "zh"  # helper -> owner (zh)
    assert wa.send_message.call_args.kwargs["buttons"]


async def test_audio_without_provider_asks_to_type(
    migrated_engine: AsyncEngine, seeded: dict, settings: Settings
) -> None:
    wa = AsyncMock()
    wa.send_message.return_value.id = "wamid.x"
    outbound = OutboundClient(wa)
    deps = ConversationDeps(
        engine=migrated_engine,
        llm_client=AsyncMock(),
        prompt_loader=PromptLoader(),
        draft_store=DraftStore(fakeredis.FakeAsyncRedis()),
        session=SessionStateMachine(fakeredis.FakeAsyncRedis()),
        transcript_store=PendingTranscriptStore(fakeredis.FakeAsyncRedis()),
        outbound=outbound,
        wa_client=wa,
        speech_provider=None,
    )
    handler = make_dispatch_handler(migrated_engine, outbound, settings, deps)
    envelope = WebhookEnvelope(
        message_id="wamid.audio-2",
        wa_id=str(seeded["helper_wa"]),
        message_type=InboundMessageType.AUDIO,
        received_at=datetime.now(UTC),
        media_id="media-abc",
    )
    await handler(_fields(envelope))
    assert "语音" in wa.send_message.call_args.kwargs["text"]
