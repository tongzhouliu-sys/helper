"""Three-logical-model smoke acceptance case (DEVELOPMENT_PLAN.md E2-T01):
gen-main/gen-light/embed all callable through one client, stubbed rather
than hitting a real gateway; log lines carry the space_id cost tag.
"""

import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from worker.llm.client import EMBED, GEN_LIGHT, GEN_MAIN, LLMClient


def _fake_chat_response(content: str, prompt_tokens: int = 12, completion_tokens: int = 4):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
    )


def _fake_embed_response(vector: list[float], prompt_tokens: int = 6):
    return SimpleNamespace(
        data=[SimpleNamespace(embedding=vector)],
        usage=SimpleNamespace(prompt_tokens=prompt_tokens),
    )


@pytest.fixture
def client() -> LLMClient:
    return LLMClient(api_base="http://localhost:4000", api_key="sk-test")


@pytest.mark.parametrize("model", [GEN_MAIN, GEN_LIGHT])
async def test_chat_smoke_call_for_each_logical_model(
    client: LLMClient, model: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_mock = AsyncMock(return_value=_fake_chat_response("ok"))
    monkeypatch.setattr(client._client.chat.completions, "create", create_mock)

    result = await client.chat(
        model=model, messages=[{"role": "user", "content": "hi"}], space_id="space-1"
    )

    assert result.text == "ok"
    assert result.prompt_tokens == 12
    assert result.completion_tokens == 4
    create_mock.assert_awaited_once_with(
        model=model, messages=[{"role": "user", "content": "hi"}], user="space-1"
    )


async def test_embed_smoke_call(client: LLMClient, monkeypatch: pytest.MonkeyPatch) -> None:
    create_mock = AsyncMock(return_value=_fake_embed_response([0.1, 0.2, 0.3]))
    monkeypatch.setattr(client._client.embeddings, "create", create_mock)

    result = await client.embed(model=EMBED, input="厨房台面标准", space_id="space-1")

    assert result.vector == [0.1, 0.2, 0.3]
    assert result.prompt_tokens == 6
    create_mock.assert_awaited_once_with(model=EMBED, input="厨房台面标准", user="space-1")


async def test_chat_call_logs_space_id_cost_tag(
    client: LLMClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(
        client._client.chat.completions, "create", AsyncMock(return_value=_fake_chat_response("ok"))
    )

    with caplog.at_level(logging.INFO, logger="worker.llm.client"):
        await client.chat(
            model=GEN_MAIN, messages=[{"role": "user", "content": "hi"}], space_id="space-42"
        )

    assert any("space_id=space-42" in record.message for record in caplog.records)
    assert any(f"model={GEN_MAIN}" in record.message for record in caplog.records)


async def test_embed_call_logs_space_id_cost_tag(
    client: LLMClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(
        client._client.embeddings, "create", AsyncMock(return_value=_fake_embed_response([0.1]))
    )

    with caplog.at_level(logging.INFO, logger="worker.llm.client"):
        await client.embed(model=EMBED, input="厨房", space_id="space-99")

    assert any("space_id=space-99" in record.message for record in caplog.records)


def test_client_configures_timeout_and_retries() -> None:
    client = LLMClient(
        api_base="http://localhost:4000", api_key="sk-test", timeout=5.0, max_retries=3
    )
    assert client._client.timeout == 5.0
    assert client._client.max_retries == 3


def test_client_api_base_is_swappable_to_maas_gateway() -> None:
    client = LLMClient(api_base="https://maas.rhcloud.example/v1", api_key="sk-maas")
    assert str(client._client.base_url) == "https://maas.rhcloud.example/v1/"
