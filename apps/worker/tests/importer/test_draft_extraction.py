"""Structured extraction acceptance case (DEVELOPMENT_PLAN.md E4-T04):
valid entries pass through; an entry with a disallowed layer/level
(one the running system, not import, is supposed to populate) is
dropped rather than silently accepted.
"""

import json
from unittest.mock import AsyncMock

import pytest
from prompts import PromptLoader
from worker.importer.draft_extraction import extract_entry_drafts
from worker.llm.client import GEN_MAIN, ChatResult


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_llm_client() -> AsyncMock:
    return AsyncMock()


async def test_valid_entries_are_returned(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text=json.dumps(
            {
                "entries": [
                    {
                        "layer": "l2_standard",
                        "level": "hard_standard",
                        "canonical_text": "厨房台面清洁需使用中性清洁剂",
                        "reason": "避免刮伤台面镀层",
                    },
                    {
                        "layer": "l1_fact",
                        "level": "preference",
                        "canonical_text": "家中有成员对香精过敏",
                        "reason": "文档明确说明",
                    },
                ]
            }
        ),
        prompt_tokens=1,
        completion_tokens=1,
    )

    drafts = await extract_entry_drafts(
        fake_llm_client, prompt_loader, document_text="...", space_id="space-1"
    )

    assert len(drafts) == 2
    assert drafts[0].canonical_text == "厨房台面清洁需使用中性清洁剂"
    fake_llm_client.chat.assert_awaited_once()
    assert fake_llm_client.chat.call_args.kwargs["model"] == GEN_MAIN


async def test_entry_with_disallowed_layer_is_dropped(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text=json.dumps(
            {
                "entries": [
                    {
                        "layer": "l4_consensus_history",
                        "level": "hard_standard",
                        "canonical_text": "should never come from import",
                        "reason": "system-populated layer only",
                    },
                    {
                        "layer": "l2_standard",
                        "level": "safety_redline",
                        "canonical_text": "宝宝哭闹时立即查看",
                        "reason": "安全第一",
                    },
                ]
            }
        ),
        prompt_tokens=1,
        completion_tokens=1,
    )

    drafts = await extract_entry_drafts(
        fake_llm_client, prompt_loader, document_text="...", space_id="space-1"
    )

    assert len(drafts) == 1
    assert drafts[0].canonical_text == "宝宝哭闹时立即查看"


async def test_no_entries_returns_empty_list(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text=json.dumps({"entries": []}), prompt_tokens=1, completion_tokens=1
    )

    drafts = await extract_entry_drafts(
        fake_llm_client, prompt_loader, document_text="...", space_id="space-1"
    )

    assert drafts == []
