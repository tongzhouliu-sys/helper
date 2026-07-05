"""U3 instant translation acceptance case (DEVELOPMENT_PLAN.md E2-T08):
always re-translates via the LLM with whatever glossary of frozen terms
deliver() passes in (empty for now), never reads U2's same-call preview.
"""

from unittest.mock import AsyncMock

import pytest
from prompts import PromptLoader
from worker.llm.client import GEN_LIGHT, ChatResult
from worker.translate.instant import translate_instant


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_llm_client() -> AsyncMock:
    return AsyncMock()


async def test_translate_instant_returns_llm_output_stripped(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text="  The kitchen counter still has oil residue  \n",
        prompt_tokens=1,
        completion_tokens=1,
    )

    result = await translate_instant(
        fake_llm_client,
        prompt_loader,
        source_lang="zh",
        target_lang="en",
        source_text="厨房台面还有油渍",
        space_id="space-1",
    )

    assert result.text == "The kitchen counter still has oil residue"
    call_kwargs = fake_llm_client.chat.call_args.kwargs
    assert call_kwargs["model"] == GEN_LIGHT
    assert call_kwargs["space_id"] == "space-1"


async def test_translate_instant_renders_empty_glossary_as_none(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(text="ok", prompt_tokens=1, completion_tokens=1)

    await translate_instant(
        fake_llm_client,
        prompt_loader,
        source_lang="zh",
        target_lang="en",
        source_text="厨房台面还有油渍",
        space_id="space-1",
    )

    user_message = fake_llm_client.chat.call_args.kwargs["messages"][1]["content"]
    assert "(none)" in user_message
    assert "厨房台面还有油渍" in user_message


async def test_translate_instant_renders_glossary_terms(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(text="ok", prompt_tokens=1, completion_tokens=1)

    await translate_instant(
        fake_llm_client,
        prompt_loader,
        source_lang="zh",
        target_lang="en",
        source_text="厨房台面还有油渍",
        space_id="space-1",
        glossary=[("台面", "counter")],
    )

    user_message = fake_llm_client.chat.call_args.kwargs["messages"][1]["content"]
    assert "台面 = counter" in user_message
