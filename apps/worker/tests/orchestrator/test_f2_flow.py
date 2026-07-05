"""F2 (helper -> owner) acceptance case (DEVELOPMENT_PLAN.md E3-T03):
helper voice question -> self-confirmed transcript -> the same U1/U2
pipeline F1 uses, just with the roles/language pair reversed -> the owner
receives the translation *and* a cultural annotation, both through the
one deliver() send gate (deliver_with_optional_annotation adds no second
path for the confirmed content — only a follow-up annotation message).

Needs a real migrated Postgres (assemble_context, member/episode
lookups); skips if unreachable, same pattern as
apps/worker/tests/deliver/test_deliver.py.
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
from prompts import PromptLoader
from schemas.enums import EventType
from schemas.tokens import ConfirmationToken
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.llm.client import ChatResult
from worker.orchestrator.f2_delivery import deliver_with_optional_annotation
from worker.outbound import OutboundClient
from worker.speech.pipeline import confirm_transcript_and_generate_draft, handle_inbound_voice
from worker.speech.provider import AsrResult
from worker.speech.transcript_store import PendingTranscriptStore
from worker.state.drafts import DraftStore

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"
TOKEN_SECRET = "f2-test-token-secret"
HELPER_SOURCE_TEXT = "Just a heads up, the baby formula is almost finished, could you arrange more?"
TRANSLATED_TEXT = "跟您说一下，宝宝的奶粉快用完了，麻烦安排购买。"
ANNOTATION_TEXT = "这句话用了比较委婉的提醒语气，并非抱怨，只是提前告知以便安排。"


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
        "owner_wa_id": owner_wa_id,
        "helper_wa_id": helper_wa_id,
    }


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_pywa_client() -> AsyncMock:
    client = AsyncMock()
    client.get_media_url.return_value.url = "https://media.example/voice.ogg"
    client.get_media_bytes.return_value = b"fake-audio-bytes"
    client.send_message.return_value.id = "wamid.f2-1"
    return client


@pytest.fixture
def outbound(fake_pywa_client: AsyncMock) -> OutboundClient:
    return OutboundClient(fake_pywa_client)


@pytest.fixture
def transcript_store() -> PendingTranscriptStore:
    return PendingTranscriptStore(fakeredis.FakeAsyncRedis())


@pytest.fixture
def worker_draft_store() -> DraftStore:
    return DraftStore(fakeredis.FakeAsyncRedis())


def _draft_json(source_text: str) -> str:
    return json.dumps(
        {
            "draft_id": "f2-draft",
            "event_type": "issue_request",
            "source_lang": "en",
            "target_lang": "zh",
            "source_text": source_text,
            "target_text": "(same-call preview, unused)",
            "referenced_entries": [],
            "level": None,
            "confirm_strength": "option",
            "tone_flags": [],
            "reused_frozen_translation": False,
        }
    )


async def test_f2_helper_voice_question_delivers_translation_and_annotation_to_owner(
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    fake_pywa_client: AsyncMock,
    transcript_store: PendingTranscriptStore,
    worker_draft_store: DraftStore,
) -> None:
    helper_id = str(seeded_space["helper_id"])
    thread_id = uuid.uuid4()

    # §5.6: helper's voice, ASR hint = helper's own preferred language.
    fake_provider = AsyncMock()
    fake_provider.asr.return_value = AsrResult(
        text=HELPER_SOURCE_TEXT, confidence=0.9, detected_language="en"
    )
    await handle_inbound_voice(
        provider=fake_provider,
        wa_client=fake_pywa_client,
        outbound=outbound,
        transcript_store=transcript_store,
        media_id="media-f2-1",
        member_id=helper_id,
        wa_id=str(seeded_space["helper_wa_id"]),
        preferred_language="en",
        space_id=seeded_space["space_id"],  # type: ignore[arg-type]
        thread_id=thread_id,
        speaker_role="helper",
        target_lang="zh",
    )
    # transcript sent back to the helper, in the helper's own language,
    # for self-confirmation (product rule 2.2.3) — never auto-translated.
    assert fake_pywa_client.send_message.call_args.kwargs["text"] == HELPER_SOURCE_TEXT

    # "确认": the confirmed transcript drives the same U1/U2 pipeline F1 uses.
    fake_llm_client = AsyncMock()
    fake_llm_client.chat.side_effect = [
        ChatResult(text=HELPER_SOURCE_TEXT, prompt_tokens=1, completion_tokens=1),  # U1
        ChatResult(  # U2
            text=_draft_json(HELPER_SOURCE_TEXT), prompt_tokens=1, completion_tokens=1
        ),
    ]
    draft_id = str(uuid.uuid4())
    generation = await confirm_transcript_and_generate_draft(
        transcript_store=transcript_store,
        draft_store=worker_draft_store,
        llm_client=fake_llm_client,
        prompt_loader=prompt_loader,
        context_engine=migrated_engine,
        member_id=helper_id,
        draft_id=draft_id,
        event_type=EventType.ISSUE_REQUEST,
        canonical_language="zh",
    )
    assert generation.success is True

    # confirm-button "send" fast path (E2-T07): issues the same
    # ConfirmationToken deliver() always requires (G6 item 1).
    token = ConfirmationToken(TOKEN_SECRET).issue(draft_id, helper_id, 300)

    # deliver-time translation, then the follow-up cultural annotation:
    # two distinct LLM calls sharing this one client instance.
    deliver_llm_client = AsyncMock()
    deliver_llm_client.chat.side_effect = [
        ChatResult(text=TRANSLATED_TEXT, prompt_tokens=1, completion_tokens=1),
        ChatResult(text=ANNOTATION_TEXT, prompt_tokens=1, completion_tokens=1),
    ]

    result = await deliver_with_optional_annotation(
        draft_id=draft_id,
        member_id=helper_id,
        confirmation_token=token,
        token_secret=TOKEN_SECRET,
        engine=migrated_engine,
        draft_store=worker_draft_store,
        llm_client=deliver_llm_client,
        prompt_loader=prompt_loader,
        outbound=outbound,
    )

    assert result.target_text == TRANSLATED_TEXT

    # Both messages went to the owner (F2's recipient), through the same
    # outbound client deliver() already used — no second send path.
    sent_texts = [call.kwargs["text"] for call in fake_pywa_client.send_message.call_args_list]
    assert sent_texts[-2:] == [TRANSLATED_TEXT, ANNOTATION_TEXT]
    recipients = {call.kwargs["to"] for call in fake_pywa_client.send_message.call_args_list[-2:]}
    assert recipients == {seeded_space["owner_wa_id"]}

    async with migrated_engine.connect() as conn:
        event_row = (
            (
                await conn.execute(
                    text("SELECT initiator_id, state FROM communication_event WHERE id = :id"),
                    {"id": result.event_id},
                )
            )
            .mappings()
            .one()
        )
    assert event_row["initiator_id"] == seeded_space["helper_id"]
    assert event_row["state"] == "delivered"


async def test_f2_annotation_is_skipped_when_owner_initiates(
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    fake_pywa_client: AsyncMock,
    worker_draft_store: DraftStore,
) -> None:
    owner_id = str(seeded_space["owner_id"])
    thread_id = uuid.uuid4()
    draft_id = str(uuid.uuid4())

    await worker_draft_store.save(
        owner_id,
        draft_id,
        {
            "space_id": str(seeded_space["space_id"]),
            "thread_id": str(thread_id),
            "draft": {
                "event_type": "issue_request",
                "source_lang": "zh",
                "target_lang": "en",
                "source_text": "厨房台面还有油渍",
                "referenced_entries": [],
                "level": "hard_standard",
            },
        },
    )
    token = ConfirmationToken(TOKEN_SECRET).issue(draft_id, owner_id, 300)

    deliver_llm_client = AsyncMock()
    deliver_llm_client.chat.return_value = ChatResult(
        text="The kitchen counter still has oil residue", prompt_tokens=1, completion_tokens=1
    )

    await deliver_with_optional_annotation(
        draft_id=draft_id,
        member_id=owner_id,
        confirmation_token=token,
        token_secret=TOKEN_SECRET,
        engine=migrated_engine,
        draft_store=worker_draft_store,
        llm_client=deliver_llm_client,
        prompt_loader=prompt_loader,
        outbound=outbound,
    )

    # F1 (owner-initiated): exactly one send (the delivered translation),
    # no annotation follow-up, and only one LLM call (translation only).
    assert fake_pywa_client.send_message.await_count == 1
    assert deliver_llm_client.chat.await_count == 1
