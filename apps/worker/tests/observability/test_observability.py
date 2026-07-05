"""Observability + cost accounting (DEVELOPMENT_PLAN.md E6-T04, §9):
per-space LLM cost report, trace_id continuity through the chain, and
alert rules firing on a degraded metric.
"""

import fakeredis
import pytest
from schemas.drafts import InboundMessageType, WebhookEnvelope
from worker.observability.alerts import (
    evaluate_phone_quality,
    evaluate_template_success_rate,
    load_alert_rules,
)
from worker.observability.cost import (
    CostRecorder,
    call_cost_usd,
    run_monthly_cost_report,
)
from worker.observability.tracing import current_trace_id, trace_id_var, use_trace_id

# --- cost accounting --------------------------------------------------------


def test_call_cost_scales_with_tokens() -> None:
    assert call_cost_usd("gen-main", 1000, 1000) == pytest.approx(0.018)
    assert call_cost_usd("unknown-model", 1000, 1000) == 0.0


async def test_cost_report_aggregates_per_space() -> None:
    recorder = CostRecorder(fakeredis.FakeAsyncRedis())
    await recorder.record(
        space_id="space-a",
        model="gen-main",
        prompt_tokens=1000,
        completion_tokens=0,
        month="2026-07",
    )
    await recorder.record(
        space_id="space-a",
        model="gen-light",
        prompt_tokens=1000,
        completion_tokens=0,
        month="2026-07",
    )
    await recorder.record(
        space_id="space-b",
        model="gen-main",
        prompt_tokens=2000,
        completion_tokens=0,
        month="2026-07",
    )

    report = await recorder.monthly_report(month="2026-07")
    assert set(report.keys()) == {"space-a", "space-b"}
    assert report["space-a"] == pytest.approx(0.003 + 0.0008)
    assert report["space-b"] == pytest.approx(0.006)


async def test_cost_report_job_returns_report() -> None:
    redis = fakeredis.FakeAsyncRedis()
    await CostRecorder(redis).record(
        space_id="s1", model="gen-main", prompt_tokens=1000, completion_tokens=0, month="2026-07"
    )
    report = await run_monthly_cost_report({"redis": redis}, month="2026-07")
    assert report["s1"] == pytest.approx(0.003)


# --- trace_id continuity ----------------------------------------------------


def test_trace_id_flows_webhook_to_worker_to_deliver() -> None:
    # api side: request trace bound, envelope stamped as router.py does.
    from api.logging import trace_id_var as api_trace_var

    token = api_trace_var.set("trace-abc")
    try:
        envelope = WebhookEnvelope(
            message_id="m1",
            wa_id="123",
            message_type=InboundMessageType.TEXT,
            received_at="2026-07-05T00:00:00Z",  # type: ignore[arg-type]
            text="hi",
        )
        traced = envelope.model_copy(update={"trace_id": api_trace_var.get()})
    finally:
        api_trace_var.reset(token)

    assert traced.trace_id == "trace-abc"

    # worker side: dispatch binds it; deliver-stage code reads the same id.
    assert current_trace_id() == "-"
    with use_trace_id(traced.trace_id):
        assert trace_id_var.get() == "trace-abc"  # generation stage
        assert current_trace_id() == "trace-abc"  # deliver stage
    assert current_trace_id() == "-"  # unbound after handling


# --- alerts -----------------------------------------------------------------


def test_alert_rules_load() -> None:
    rules = load_alert_rules()
    assert "template_send_success_rate" in rules
    assert "phone_number_quality" in rules


def test_low_success_rate_triggers_alert() -> None:
    rules = load_alert_rules()
    assert evaluate_template_success_rate("msg_delivery_zh", 0.99, rules) is None
    alert = evaluate_template_success_rate("msg_delivery_zh", 0.5, rules)
    assert alert is not None
    assert alert.severity == "warning"


def test_red_phone_quality_triggers_critical_alert() -> None:
    rules = load_alert_rules()
    assert evaluate_phone_quality("GREEN", rules) is None
    alert = evaluate_phone_quality("RED", rules)
    assert alert is not None
    assert alert.severity == "critical"
