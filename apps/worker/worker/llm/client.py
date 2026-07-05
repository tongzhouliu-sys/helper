"""LiteLLM Proxy gateway client (§5.2).

Business code only ever names a logical model — GEN_MAIN/GEN_LIGHT/EMBED
below, matching infra/llm/router.yaml's model_list entries. The real
provider/model and, if repointed at the RHCloud MaaS gateway (QT2), the
api_base, live entirely in that router config and this client's
constructor args; no caller of chat()/embed() needs to change either way.

Timeout and retry are the OpenAI SDK's own built-in handling (it retries
on timeouts/5xx/429 with backoff) — no hand-rolled retry loop needed.
"""

import logging
import time
from dataclasses import dataclass
from typing import Any

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)

GEN_MAIN = "gen-main"
GEN_LIGHT = "gen-light"
EMBED = "embed"

DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 2


@dataclass(frozen=True)
class ChatResult:
    text: str
    prompt_tokens: int
    completion_tokens: int


@dataclass(frozen=True)
class EmbedResult:
    vector: list[float]
    prompt_tokens: int


class LLMClient:
    def __init__(
        self,
        api_base: str,
        api_key: str,
        *,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        cost_recorder: Any = None,
    ) -> None:
        self._client = AsyncOpenAI(
            base_url=api_base, api_key=api_key, timeout=timeout, max_retries=max_retries
        )
        #: Optional worker.observability.cost.CostRecorder; when set, each
        #: call's token cost is accumulated per space_id (§9). Kept as a
        #: duck-typed dependency so this client doesn't import observability.
        self._cost_recorder = cost_recorder

    async def chat(
        self, *, model: str, messages: list[dict[str, str]], space_id: str
    ) -> ChatResult:
        started = time.perf_counter()
        response = await self._client.chat.completions.create(
            model=model,
            messages=messages,  # type: ignore[arg-type]
            user=space_id,
        )
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        usage = response.usage
        prompt_tokens = usage.prompt_tokens if usage else 0
        completion_tokens = usage.completion_tokens if usage else 0
        logger.info(
            "llm_call model=%s space_id=%s prompt_tokens=%s completion_tokens=%s duration_ms=%s",
            model,
            space_id,
            prompt_tokens,
            completion_tokens,
            duration_ms,
        )
        if self._cost_recorder is not None:
            await self._cost_recorder.record(
                space_id=space_id,
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
        return ChatResult(
            text=response.choices[0].message.content or "",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    async def embed(self, *, model: str, input: str, space_id: str) -> EmbedResult:
        started = time.perf_counter()
        response = await self._client.embeddings.create(model=model, input=input, user=space_id)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        usage = response.usage
        prompt_tokens = usage.prompt_tokens if usage else 0
        logger.info(
            "llm_call model=%s space_id=%s prompt_tokens=%s duration_ms=%s",
            model,
            space_id,
            prompt_tokens,
            duration_ms,
        )
        return EmbedResult(vector=list(response.data[0].embedding), prompt_tokens=prompt_tokens)
