from unittest.mock import AsyncMock

import pytest
from prompts import PromptLoader
from worker.llm.client import ChatResult
from worker.orchestrator.intent import normalize_intent


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_llm_client() -> AsyncMock:
    return AsyncMock()


async def test_normalize_intent_returns_canonical_text(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text="厨房台面清洁问题", prompt_tokens=10, completion_tokens=5
    )

    result = await normalize_intent(
        fake_llm_client,
        prompt_loader,
        speaker_role="owner",
        source_lang="zh",
        source_text="厨房",
        space_id="space-1",
    )

    assert result.is_ambiguous is False
    assert result.canonical_text == "厨房台面清洁问题"
    fake_llm_client.chat.assert_awaited_once()
    call_kwargs = fake_llm_client.chat.call_args.kwargs
    assert call_kwargs["space_id"] == "space-1"
    assert call_kwargs["model"] == "gen-light"


async def test_normalize_intent_detects_ambiguous_marker(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text="AMBIGUOUS: 您是指哪件衣服？", prompt_tokens=10, completion_tokens=5
    )

    result = await normalize_intent(
        fake_llm_client,
        prompt_loader,
        speaker_role="helper",
        source_lang="zh",
        source_text="这件怎么弄",
        space_id="space-1",
    )

    assert result.is_ambiguous is True
    assert result.clarifying_question == "您是指哪件衣服？"
    assert result.canonical_text is None


async def test_normalize_intent_fills_task_template_with_input(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(text="ok", prompt_tokens=1, completion_tokens=1)

    await normalize_intent(
        fake_llm_client,
        prompt_loader,
        speaker_role="owner",
        source_lang="zh",
        source_text="厨房台面还有油渍",
        space_id="space-1",
    )

    messages = fake_llm_client.chat.call_args.kwargs["messages"]
    user_message = next(m["content"] for m in messages if m["role"] == "user")
    assert "厨房台面还有油渍" in user_message
    assert "owner" in user_message
