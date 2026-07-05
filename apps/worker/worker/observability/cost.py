"""Per-space LLM cost accounting (§9 "成本记账"): every gateway call is
already tagged with space_id (E2-T01); this accumulates its token cost
into a Redis counter keyed by (month, space_id), and a monthly job reports
each household's AI spend. Redis-backed (not one of the 17 schema
entities) — accounting scratch that a report reads, same posture as the
import-job store.
"""

import logging
from datetime import UTC, datetime
from typing import Any

from redis.asyncio import Redis

logger = logging.getLogger(__name__)

_KEY_PREFIX = "llm_cost:"
COST_REPORT_JOB_NAME = "run_monthly_cost_report"

#: Indicative gateway list prices (USD per 1k tokens). The exact numbers
#: are config, not contract — swap when the MaaS gateway's pricing is
#: pinned (QT2); the accounting shape doesn't change.
MODEL_RATES_USD_PER_1K: dict[str, dict[str, float]] = {
    "gen-main": {"prompt": 0.003, "completion": 0.015},
    "gen-light": {"prompt": 0.0008, "completion": 0.004},
    "embed": {"prompt": 0.0001, "completion": 0.0},
}


def _month_key(month: str, space_id: str) -> str:
    return f"{_KEY_PREFIX}{month}:{space_id}"


def current_month() -> str:
    return datetime.now(UTC).strftime("%Y-%m")


def call_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    rate = MODEL_RATES_USD_PER_1K.get(model)
    if rate is None:
        return 0.0
    return round(
        (prompt_tokens * rate["prompt"] + completion_tokens * rate["completion"]) / 1000.0, 6
    )


class CostRecorder:
    def __init__(self, redis_main: Redis) -> None:
        self._redis = redis_main

    async def record(
        self,
        *,
        space_id: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        month: str | None = None,
    ) -> float:
        cost = call_cost_usd(model, prompt_tokens, completion_tokens)
        if cost:
            await self._redis.incrbyfloat(_month_key(month or current_month(), space_id), cost)
        return cost

    async def monthly_report(self, *, month: str | None = None) -> dict[str, float]:
        """{space_id: total_usd} for the given month (default: this month)."""
        m = month or current_month()
        pattern = f"{_KEY_PREFIX}{m}:*"
        report: dict[str, float] = {}
        async for key in self._redis.scan_iter(match=pattern):
            key_str = key.decode() if isinstance(key, bytes) else key
            space_id = key_str.rsplit(":", 1)[-1]
            raw = await self._redis.get(key_str)
            report[space_id] = round(float(raw), 6) if raw is not None else 0.0
        return report


async def run_monthly_cost_report(
    ctx: dict[str, Any], *, month: str | None = None
) -> dict[str, float]:
    """arq entrypoint (name == COST_REPORT_JOB_NAME): logs and returns the
    per-space LLM cost report for the month (default: current)."""
    recorder = CostRecorder(ctx["redis"])
    report = await recorder.monthly_report(month=month)
    logger.info("monthly_llm_cost month=%s report=%s", month or current_month(), report)
    return report
