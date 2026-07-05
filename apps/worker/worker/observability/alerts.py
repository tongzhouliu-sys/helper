"""Alert evaluation (§9): turn incoming delivery metrics / Meta quality
webhooks into alerts against infra/observability/alerts.yaml. Pure
functions so a metric snapshot deterministically produces (or doesn't) an
alert — the webhook handler and any polling job both call evaluate_*.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_RULES_PATH = Path(__file__).resolve().parents[4] / "infra" / "observability" / "alerts.yaml"


@dataclass(frozen=True)
class Alert:
    kind: str
    severity: str
    detail: str


def load_alert_rules(path: Path = DEFAULT_RULES_PATH) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        return dict(yaml.safe_load(f)["rules"])


def evaluate_template_success_rate(
    template_name: str, success_rate: float, rules: dict[str, Any]
) -> Alert | None:
    rule = rules["template_send_success_rate"]
    if success_rate < rule["min"]:
        return Alert(
            kind="template_send_success_rate",
            severity=rule["severity"],
            detail=f"{template_name} success_rate={success_rate:.2f} < {rule['min']}",
        )
    return None


def evaluate_phone_quality(quality_rating: str, rules: dict[str, Any]) -> Alert | None:
    rule = rules["phone_number_quality"]
    if quality_rating.upper() in {r.upper() for r in rule["alert_on"]}:
        return Alert(
            kind="phone_number_quality",
            severity=rule["severity"],
            detail=f"phone number quality rating = {quality_rating}",
        )
    return None
