"""Voice pipeline acceptance case (DEVELOPMENT_PLAN.md E3-T01): a voice
fixture's bytes flow through download -> ASR -> the transcript is sent
back for the speaker's own confirmation -> confirming it drives the same
U1/U2 draft pipeline a typed message would. Also covers the low-
confidence branch, which asks for a re-record instead of proceeding.

The draft-generation half needs a real migrated Postgres (assemble_context
queries thread history / FKB retrieval); skips if unreachable, same
pattern as apps/worker/tests/orchestrator/test_delivery.py.
"""

import os
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import fakeredis
import psycopg
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from prompts import PromptLoader
from schemas.enums import EventType
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.llm.client import ChatResult
from worker.outbound import OutboundClient
from worker.speech.pipeline import (
    RECORD_AGAIN_TEXT,
    VOICE_CONFIRM_BUTTONS,
    confirm_transcript_and_generate_draft,
    handle_inbound_voice,
)
from worker.speech.provider import AsrResult
from worker.speech.transcript_store import PendingTranscriptStore
from worker.state.drafts import DraftStore

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
FIXTURES = Path(__file__).parent / "fixtures"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"
MEMBER_ID = "22222222-2222-2222-2222-222222222222"
WA_ID = "6591234567"


def _psycopg_dsn(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://")


@pytest.fixture
def voice_bytes() -> bytes:
    return (FIXTURES / "sample_voice.ogg").read_bytes()


@pytest.fixture
def fake_pywa_client(voice_bytes: bytes) -> AsyncMock:
    client = AsyncMock()
    client.get_media_url.return_value = SimpleNamespace(url="https://media.example/voice.ogg")
    client.get_media_bytes.return_value = voice_bytes
    client.send_message.return_value.id = "wamid.voice-1"
    return client


@pytest.fixture
def outbound(fake_pywa_client: AsyncMock) -> OutboundClient:
    return OutboundClient(fake_pywa_client)


@pytest.fixture
def transcript_store() -> PendingTranscriptStore:
    return PendingTranscriptStore(fakeredis.FakeAsyncRedis())


@pytest.fixture
def draft_store() -> DraftStore:
    return DraftStore(fakeredis.FakeAsyncRedis())


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_provider() -> AsyncMock:
    return AsyncMock()


async def test_high_confidence_transcript_is_saved_and_sent_back_for_confirmation(
    voice_bytes: bytes,
    fake_pywa_client: AsyncMock,
    outbound: OutboundClient,
    transcript_store: PendingTranscriptStore,
    fake_provider: AsyncMock,
) -> None:
    fake_provider.asr.return_value = AsrResult(
        text="厨房台面还有油渍", confidence=0.9, detected_language="zh"
    )
    space_id, thread_id = uuid.uuid4(), uuid.uuid4()

    result = await handle_inbound_voice(
        provider=fake_provider,
        wa_client=fake_pywa_client,
        outbound=outbound,
        transcript_store=transcript_store,
        media_id="media-1",
        member_id=MEMBER_ID,
        wa_id=WA_ID,
        preferred_language="zh",
        space_id=space_id,
        thread_id=thread_id,
        speaker_role="owner",
        target_lang="en",
    )

    assert result.text == "厨房台面还有油渍"
    fake_provider.asr.assert_awaited_once_with(voice_bytes, language_hint="zh")

    sent = fake_pywa_client.send_message.call_args.kwargs
    assert sent["text"] == "厨房台面还有油渍"
    assert [(b.callback_data, b.title) for b in sent["buttons"]] == VOICE_CONFIRM_BUTTONS

    pending = await transcript_store.get(MEMBER_ID)
    assert pending == {
        "text": "厨房台面还有油渍",
        "source_lang": "zh",
        "space_id": str(space_id),
        "thread_id": str(thread_id),
        "speaker_role": "owner",
        "target_lang": "en",
    }


async def test_low_confidence_asr_asks_for_a_rerecord_instead_of_confirming(
    fake_pywa_client: AsyncMock,
    outbound: OutboundClient,
    transcript_store: PendingTranscriptStore,
    fake_provider: AsyncMock,
) -> None:
    fake_provider.asr.return_value = AsrResult(text="???", confidence=0.2, detected_language="zh")

    result = await handle_inbound_voice(
        provider=fake_provider,
        wa_client=fake_pywa_client,
        outbound=outbound,
        transcript_store=transcript_store,
        media_id="media-1",
        member_id=MEMBER_ID,
        wa_id=WA_ID,
        preferred_language="zh",
        space_id=uuid.uuid4(),
        thread_id=uuid.uuid4(),
        speaker_role="owner",
        target_lang="en",
    )

    assert result.confidence == 0.2
    fake_pywa_client.send_message.assert_awaited_once_with(to=WA_ID, text=RECORD_AGAIN_TEXT)
    assert await transcript_store.get(MEMBER_ID) is None


# --- confirm -> draft generation: needs a real migrated Postgres ----------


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


def _draft_json(source_text: str) -> str:
    import json

    return json.dumps(
        {
            "draft_id": "voice-draft",
            "event_type": "issue_request",
            "source_lang": "zh",
            "target_lang": "en",
            "source_text": source_text,
            "target_text": "(same-call preview, unused)",
            "referenced_entries": [],
            "level": "hard_standard",
            "confirm_strength": "option",
            "tone_flags": [],
            "reused_frozen_translation": False,
        }
    )


async def test_confirmed_transcript_drives_the_existing_draft_pipeline(
    migrated_engine: AsyncEngine,
    voice_bytes: bytes,
    fake_pywa_client: AsyncMock,
    outbound: OutboundClient,
    transcript_store: PendingTranscriptStore,
    draft_store: DraftStore,
    prompt_loader: PromptLoader,
    fake_provider: AsyncMock,
) -> None:
    fake_provider.asr.return_value = AsrResult(
        text="厨房台面还有油渍", confidence=0.9, detected_language="zh"
    )
    space_id, thread_id = uuid.uuid4(), uuid.uuid4()

    await handle_inbound_voice(
        provider=fake_provider,
        wa_client=fake_pywa_client,
        outbound=outbound,
        transcript_store=transcript_store,
        media_id="media-1",
        member_id=MEMBER_ID,
        wa_id=WA_ID,
        preferred_language="zh",
        space_id=space_id,
        thread_id=thread_id,
        speaker_role="owner",
        target_lang="en",
    )

    fake_llm_client = AsyncMock()
    fake_llm_client.chat.side_effect = [
        ChatResult(text="厨房台面还有油渍", prompt_tokens=1, completion_tokens=1),  # U1
        ChatResult(  # U2
            text=_draft_json("厨房台面还有油渍"), prompt_tokens=1, completion_tokens=1
        ),
    ]
    draft_id = str(uuid.uuid4())

    generation = await confirm_transcript_and_generate_draft(
        transcript_store=transcript_store,
        draft_store=draft_store,
        llm_client=fake_llm_client,
        prompt_loader=prompt_loader,
        context_engine=migrated_engine,
        member_id=MEMBER_ID,
        draft_id=draft_id,
        event_type=EventType.ISSUE_REQUEST,
        canonical_language="zh",
    )

    assert generation.success is True
    assert generation.draft is not None
    assert generation.draft.source_text == "厨房台面还有油渍"

    stored = await draft_store.get(MEMBER_ID, draft_id)
    assert stored is not None
    assert stored["space_id"] == str(space_id)
    assert stored["thread_id"] == str(thread_id)
    assert stored["draft"]["source_text"] == "厨房台面还有油渍"

    # the pending transcript is consumed once it's fed into the pipeline.
    assert await transcript_store.get(MEMBER_ID) is None
