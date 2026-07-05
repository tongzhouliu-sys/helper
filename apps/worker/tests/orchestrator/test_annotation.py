"""U3 cultural annotation acceptance case (DEVELOPMENT_PLAN.md E3-T03):
NONE collapses to no annotation; any other output is passed through.
"""

from unittest.mock import AsyncMock

import pytest
from prompts import PromptLoader
from worker.llm.client import GEN_LIGHT, ChatResult
from worker.orchestrator.annotation import generate_cultural_annotation


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_llm_client() -> AsyncMock:
    return AsyncMock()


async def test_none_marker_becomes_no_annotation(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text="NONE", prompt_tokens=1, completion_tokens=1
    )

    result = await generate_cultural_annotation(
        fake_llm_client,
        prompt_loader,
        source_lang="en",
        target_lang="zh",
        source_text="thanks for the help today",
        space_id="space-1",
    )

    assert result is None
    assert fake_llm_client.chat.call_args.kwargs["model"] == GEN_LIGHT


async def test_non_none_output_is_returned_as_the_annotation(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text="  这是一句委婉的提醒，并非抱怨。  ", prompt_tokens=1, completion_tokens=1
    )

    result = await generate_cultural_annotation(
        fake_llm_client,
        prompt_loader,
        source_lang="en",
        target_lang="zh",
        source_text="just a heads up about the formula",
        space_id="space-1",
    )

    assert result == "这是一句委婉的提醒，并非抱怨。"


async def test_empty_output_becomes_no_annotation(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(text="   ", prompt_tokens=1, completion_tokens=1)

    result = await generate_cultural_annotation(
        fake_llm_client,
        prompt_loader,
        source_lang="en",
        target_lang="zh",
        source_text="ok",
        space_id="space-1",
    )

    assert result is None
