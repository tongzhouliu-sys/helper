"""Safety-redline back-translation acceptance case (DEVELOPMENT_PLAN.md
E3-T06): the delivered target-language text is translated back into the
sender's own language, so the sender can verify a safety-critical
message rendered correctly.
"""

from unittest.mock import AsyncMock

import pytest
from prompts import PromptLoader
from worker.llm.client import ChatResult
from worker.translate.redline_backtranslate import generate_back_translation


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


async def test_back_translation_swaps_source_and_target(prompt_loader: PromptLoader) -> None:
    fake_llm_client = AsyncMock()
    fake_llm_client.chat.return_value = ChatResult(
        text="宝宝哭闹时，先放下手边工作去查看", prompt_tokens=1, completion_tokens=1
    )

    result = await generate_back_translation(
        fake_llm_client,
        prompt_loader,
        translated_text="When the baby is crying, stop what you're doing and check on them first.",
        source_lang="zh",
        target_lang="en",
        space_id="space-1",
    )

    assert result == "宝宝哭闹时，先放下手边工作去查看"
    task_prompt = fake_llm_client.chat.call_args.kwargs["messages"][1]["content"]
    # translating *back*: source_lang/target_lang are swapped relative to
    # the original delivery direction.
    assert "Source language: en" in task_prompt
    assert "Target language: zh" in task_prompt
