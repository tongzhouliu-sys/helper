"""Draft delivery + modify loop acceptance case (DEVELOPMENT_PLAN.md
E2-T06): stub-environment generate -> modify -> re-deliver, and the
button payload matching pywa's contract. Needs a real, migrated Postgres
(for assemble_context's thread-history query); skips if unreachable.
"""

import json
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
from schemas.enums import EventType
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.llm.client import ChatResult
from worker.orchestrator.delivery import (
    DRAFT_CONFIRM_BUTTONS,
    modify_draft,
    send_draft_conflict_prompt,
    send_draft_for_confirmation,
)
from worker.orchestrator.draft import (
    MANUAL_PROMPT_FALLBACK_TEXT,
    DraftGenerationResult,
    generate_draft,
)
from worker.outbound import OutboundClient
from worker.state.drafts import DraftStore

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


def _psycopg_dsn(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://")


def _draft_json(**overrides: object) -> str:
    base = {
        "draft_id": "d_1",
        "event_type": "issue_request",
        "source_lang": "zh",
        "target_lang": "en",
        "source_text": "厨房台面还有油渍",
        "target_text": "The kitchen counter still has oil residue",
        "referenced_entries": [],
        "level": "hard_standard",
        "confirm_strength": "option",
        "tone_flags": [],
        "reused_frozen_translation": False,
    }
    base.update(overrides)
    return json.dumps(base)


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


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_llm_client() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def fake_pywa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_message.return_value.id = "wamid.stub-1"
    return client


@pytest.fixture
def outbound(fake_pywa_client: AsyncMock) -> OutboundClient:
    return OutboundClient(fake_pywa_client)


@pytest.fixture
def draft_store(redis) -> DraftStore:  # noqa: ANN001 - fixture from conftest
    return DraftStore(redis)


# --- button contract ------------------------------------------------------


def test_draft_confirm_buttons_are_exactly_three_send_modify_cancel() -> None:
    assert len(DRAFT_CONFIRM_BUTTONS) == 3
    ids = [callback_data for callback_data, _title in DRAFT_CONFIRM_BUTTONS]
    assert ids == ["draft_send", "draft_modify", "draft_cancel"]


async def test_send_draft_for_confirmation_matches_pywa_button_contract(
    outbound: OutboundClient, fake_pywa_client: AsyncMock
) -> None:
    from schemas.drafts import DraftOutput

    draft = DraftOutput.model_validate_json(_draft_json())
    result = DraftGenerationResult(success=True, draft=draft)

    send_result = await send_draft_for_confirmation(outbound, "6591234567", result)

    assert send_result.wa_message_id == "wamid.stub-1"
    call_kwargs = fake_pywa_client.send_message.call_args.kwargs
    assert call_kwargs["text"] == draft.source_text
    sent_buttons = call_kwargs["buttons"]
    assert len(sent_buttons) == 3
    assert [(b.callback_data, b.title) for b in sent_buttons] == DRAFT_CONFIRM_BUTTONS


async def test_send_draft_for_confirmation_sends_fallback_text_when_degraded(
    outbound: OutboundClient, fake_pywa_client: AsyncMock
) -> None:
    result = DraftGenerationResult(success=False, fallback_text=MANUAL_PROMPT_FALLBACK_TEXT)

    await send_draft_for_confirmation(outbound, "6591234567", result)

    assert fake_pywa_client.send_message.call_args.kwargs["text"] == MANUAL_PROMPT_FALLBACK_TEXT


async def test_send_draft_conflict_prompt_offers_two_buttons(
    outbound: OutboundClient, fake_pywa_client: AsyncMock
) -> None:
    await send_draft_conflict_prompt(outbound, "6591234567", "existing-draft-1")

    sent_buttons = fake_pywa_client.send_message.call_args.kwargs["buttons"]
    assert {(b.callback_data, b.title) for b in sent_buttons} == {
        ("append_to_draft", "补充到当前草稿"),
        ("start_new_item", "另起新事项"),
    }


# --- stub-environment generate -> modify -> re-deliver ---------------------


async def test_generate_modify_redeliver_flow(
    migrated_engine: AsyncEngine,
    fake_llm_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    fake_pywa_client: AsyncMock,
    draft_store: DraftStore,
) -> None:
    from worker.orchestrator.context import AssembledContext
    from worker.orchestrator.intent import NormalizedIntent

    space_id = uuid.uuid4()
    thread_id = uuid.uuid4()
    member_id = "member-1"
    draft_id = "draft-1"

    # 1. generate the first draft directly (bypassing full assemble_context
    # for this step; test_context.py already covers that combination).
    empty_context = AssembledContext(
        normalized_intent=NormalizedIntent(is_ambiguous=False, canonical_text="厨房"),
        retrieved_entries=[],
        thread_history=[],
        canonical_language="zh",
        target_language="en",
    )
    fake_llm_client.chat.return_value = ChatResult(
        text=_draft_json(source_text="厨房台面还有油渍"), prompt_tokens=1, completion_tokens=1
    )
    first_result = await generate_draft(
        fake_llm_client,
        prompt_loader,
        empty_context,
        event_type=EventType.ISSUE_REQUEST,
        speaker_role="owner",
        source_lang="zh",
        source_text="厨房台面还有油渍",
        target_lang="en",
        space_id=str(space_id),
    )
    assert first_result.success is True
    await draft_store.save(
        member_id,
        draft_id,
        {
            "raw_inputs": ["厨房台面还有油渍"],
            "event_type": EventType.ISSUE_REQUEST.value,
            "speaker_role": "owner",
            "source_lang": "zh",
            "target_lang": "en",
            "draft": first_result.draft.model_dump(mode="json"),
        },
    )

    # 2. deliver it
    first_send = await send_draft_for_confirmation(outbound, "6591234567", first_result)
    assert first_send.wa_message_id == "wamid.stub-1"
    assert fake_pywa_client.send_message.call_args.kwargs["text"] == "厨房台面还有油渍"

    # 3. "modify": user adds more input; the merged text drives regeneration
    fake_llm_client.chat.return_value = ChatResult(
        text=_draft_json(source_text="厨房台面还有油渍 而且水槽也要冲一下"),
        prompt_tokens=1,
        completion_tokens=1,
    )
    modify_result = await modify_draft(
        fake_llm_client,
        prompt_loader,
        draft_store,
        migrated_engine,
        member_id=member_id,
        draft_id=draft_id,
        additional_input="而且水槽也要冲一下",
        event_type=EventType.ISSUE_REQUEST,
        speaker_role="owner",
        source_lang="zh",
        target_lang="en",
        canonical_language="zh",
        space_id=space_id,
        thread_id=thread_id,
    )
    assert modify_result.success is True
    assert modify_result.draft is not None
    assert "水槽" in modify_result.draft.source_text

    stored = await draft_store.get(member_id, draft_id)
    assert stored is not None
    assert stored["raw_inputs"] == ["厨房台面还有油渍", "而且水槽也要冲一下"]

    # 4. re-deliver the regenerated draft
    second_send = await send_draft_for_confirmation(outbound, "6591234567", modify_result)
    assert second_send.wa_message_id == "wamid.stub-1"
    assert "水槽" in fake_pywa_client.send_message.call_args.kwargs["text"]
    assert fake_pywa_client.send_message.await_count == 2
