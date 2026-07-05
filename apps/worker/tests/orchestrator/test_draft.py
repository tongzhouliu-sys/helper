"""U2 draft generation + Guard acceptance cases (DEVELOPMENT_PLAN.md
E2-T05): malformed structure intercepted and degraded, evaluative
tone_flags rejected by the Guard, and a compliant example generates
successfully. LLM calls are mocked throughout — this is Guard/pipeline
logic, not a live-model quality test.
"""

from unittest.mock import AsyncMock

import pytest
from prompts import PromptLoader
from schemas.enums import ConfirmStrength, EventType
from worker.llm.client import ChatResult
from worker.orchestrator.context import AssembledContext
from worker.orchestrator.draft import (
    MANUAL_PROMPT_FALLBACK_TEXT,
    check_g3_compliance,
    generate_draft,
)
from worker.orchestrator.intent import NormalizedIntent


def _valid_draft_json(**overrides: object) -> str:
    import json

    base = {
        "draft_id": "d_1",
        "event_type": "issue_request",
        "source_lang": "zh",
        "target_lang": "en",
        "source_text": "厨房台面还有油渍，请按标准再擦一遍",
        "target_text": "The kitchen counter still has oil residue, please wipe again per standard",
        "referenced_entries": [],
        "level": "hard_standard",
        "confirm_strength": "option",
        "tone_flags": [],
        "reused_frozen_translation": False,
    }
    base.update(overrides)
    return json.dumps(base)


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def empty_context() -> AssembledContext:
    return AssembledContext(
        normalized_intent=NormalizedIntent(is_ambiguous=False, canonical_text="厨房"),
        retrieved_entries=[],
        thread_history=[],
        canonical_language="zh",
        target_language="en",
    )


@pytest.fixture
def fake_llm_client() -> AsyncMock:
    return AsyncMock()


async def _run_generate(fake_llm_client, prompt_loader, empty_context):
    return await generate_draft(
        fake_llm_client,
        prompt_loader,
        empty_context,
        event_type=EventType.ISSUE_REQUEST,
        speaker_role="owner",
        source_lang="zh",
        source_text="厨房台面还有油渍",
        target_lang="en",
        space_id="space-1",
    )


# --- compliant example --------------------------------------------------


async def test_compliant_draft_generates_successfully_on_first_attempt(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader, empty_context: AssembledContext
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text=_valid_draft_json(), prompt_tokens=10, completion_tokens=20
    )

    result = await _run_generate(fake_llm_client, prompt_loader, empty_context)

    assert result.success is True
    assert result.draft is not None
    assert result.draft.event_type is EventType.ISSUE_REQUEST
    assert result.draft.confirm_strength is ConfirmStrength.OPTION
    assert result.fallback_text is None
    assert fake_llm_client.chat.await_count == 1


# --- malformed structure: intercepted + degraded -------------------------


async def test_malformed_json_is_retried_once_then_degrades(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader, empty_context: AssembledContext
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text="not valid json at all", prompt_tokens=5, completion_tokens=5
    )

    result = await _run_generate(fake_llm_client, prompt_loader, empty_context)

    assert result.success is False
    assert result.draft is None
    assert result.fallback_text == MANUAL_PROMPT_FALLBACK_TEXT
    assert fake_llm_client.chat.await_count == 2  # one try + one retry


async def test_schema_violation_is_retried_once_then_degrades(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader, empty_context: AssembledContext
) -> None:
    # unknown event_type value -> fails the DraftOutput enum constraint
    fake_llm_client.chat.return_value = ChatResult(
        text=_valid_draft_json(event_type="performance_review"),
        prompt_tokens=5,
        completion_tokens=5,
    )

    result = await _run_generate(fake_llm_client, prompt_loader, empty_context)

    assert result.success is False
    assert result.fallback_text == MANUAL_PROMPT_FALLBACK_TEXT
    assert fake_llm_client.chat.await_count == 2


async def test_oversized_source_text_is_retried_once_then_degrades(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader, empty_context: AssembledContext
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text=_valid_draft_json(source_text="x" * 801), prompt_tokens=5, completion_tokens=5
    )

    result = await _run_generate(fake_llm_client, prompt_loader, empty_context)

    assert result.success is False
    assert result.fallback_text == MANUAL_PROMPT_FALLBACK_TEXT


async def test_extra_unexpected_field_is_rejected_by_schema(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader, empty_context: AssembledContext
) -> None:
    import json

    payload = json.loads(_valid_draft_json())
    payload["sentiment_score"] = 0.9  # the LLM inventing a forbidden field
    fake_llm_client.chat.return_value = ChatResult(
        text=json.dumps(payload), prompt_tokens=5, completion_tokens=5
    )

    result = await _run_generate(fake_llm_client, prompt_loader, empty_context)

    assert result.success is False
    assert result.fallback_text == MANUAL_PROMPT_FALLBACK_TEXT


async def test_second_attempt_succeeding_recovers_without_degrading(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader, empty_context: AssembledContext
) -> None:
    fake_llm_client.chat.side_effect = [
        ChatResult(text="not json", prompt_tokens=1, completion_tokens=1),
        ChatResult(text=_valid_draft_json(), prompt_tokens=1, completion_tokens=1),
    ]

    result = await _run_generate(fake_llm_client, prompt_loader, empty_context)

    assert result.success is True
    assert result.draft is not None
    assert fake_llm_client.chat.await_count == 2


# --- G3 guard: evaluative tone_flags rejected ----------------------------


def test_check_g3_compliance_accepts_phrasing_hint() -> None:
    from schemas.drafts import DraftOutput

    draft = DraftOutput.model_validate_json(_valid_draft_json(tone_flags=["may_sound_accusatory"]))
    assert check_g3_compliance(draft) == []


def test_check_g3_compliance_rejects_personality_label_english() -> None:
    from schemas.drafts import DraftOutput

    draft = DraftOutput.model_validate_json(_valid_draft_json(tone_flags=["helper_is_lazy"]))
    violations = check_g3_compliance(draft)
    assert len(violations) == 1
    assert "helper_is_lazy" in violations[0]


def test_check_g3_compliance_rejects_personality_label_chinese() -> None:
    from schemas.drafts import DraftOutput

    draft = DraftOutput.model_validate_json(_valid_draft_json(tone_flags=["态度差"]))
    assert len(check_g3_compliance(draft)) == 1


async def test_evaluative_tone_flags_is_retried_then_degrades(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader, empty_context: AssembledContext
) -> None:
    fake_llm_client.chat.return_value = ChatResult(
        text=_valid_draft_json(tone_flags=["helper is careless"]),
        prompt_tokens=5,
        completion_tokens=5,
    )

    result = await _run_generate(fake_llm_client, prompt_loader, empty_context)

    assert result.success is False
    assert result.fallback_text == MANUAL_PROMPT_FALLBACK_TEXT
    assert fake_llm_client.chat.await_count == 2
