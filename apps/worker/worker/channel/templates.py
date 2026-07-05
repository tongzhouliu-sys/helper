"""Active-messaging template registry (§4.2, §5.5 item 5, G6 item 5):
infra/templates/registry.yaml is the single source of truth for which
Meta-approved template backs each (outbound_type, language) pair. This
module only reads it, validates it against schemas.enums.OutboundType,
and enforces it at send time — an unregistered outbound_type or language
is a hard, alerted refusal, not a silent fallback or best-effort guess
(mirrors deliver()'s "no token, no send" posture, G6 item 1).

tl/id language slots are `null` placeholders until E6-T01 fills them in.
"""

import logging
import time
from pathlib import Path
from typing import Any

import yaml
from pywa.errors import WhatsAppError
from pywa_async import WhatsApp
from schemas.enums import OutboundType

from worker.outbound import DeliveryOutcome, OutboundClient, SendResult

logger = logging.getLogger(__name__)

DEFAULT_REGISTRY_PATH = (
    Path(__file__).resolve().parents[4] / "infra" / "templates" / "registry.yaml"
)

#: §4.2: "自由格式消息仅可发给「24 小时内主动发过消息」的用户".
FREE_FORM_WINDOW_SECONDS = 24 * 3600

#: §4.2: "模板正文变量长度有限（约 1024 字符量级，以当期文档为准）".
TEMPLATE_VARIABLE_MAX_LENGTH = 1024


class UnregisteredOutboundTypeError(Exception):
    """The outbound_type (or its language slot) isn't in the template
    registry — a hard refusal, not a silent no-op (G6 item 5)."""


class TemplateVariableTooLongError(Exception):
    """A template body variable exceeds Meta's length limit — refuse
    rather than send a request Meta would itself reject."""


def load_template_registry(path: Path = DEFAULT_REGISTRY_PATH) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return dict(data["templates"])


def validate_registry_matches_outbound_type_enum(registry: dict[str, Any]) -> None:
    registered = set(registry.keys())
    expected = {member.value for member in OutboundType}
    if registered != expected:
        raise ValueError(
            f"template registry keys {sorted(registered)} do not match "
            f"OutboundType values {sorted(expected)}"
        )


def is_within_free_form_window(last_inbound_ts: float | None, *, now: float | None = None) -> bool:
    if last_inbound_ts is None:
        return False
    current = now if now is not None else time.time()
    return (current - last_inbound_ts) < FREE_FORM_WINDOW_SECONDS


def _resolve_template(
    registry: dict[str, Any], outbound_type: OutboundType, language: str
) -> dict[str, Any]:
    entry = registry.get(outbound_type.value)
    if entry is None:
        logger.error(
            "ALERT: outbound send refused, unregistered outbound_type=%s", outbound_type.value
        )
        raise UnregisteredOutboundTypeError(outbound_type.value)

    language_entry = entry.get(language)
    if language_entry is None:
        logger.error(
            "ALERT: outbound send refused, no registered template for outbound_type=%s language=%s",
            outbound_type.value,
            language,
        )
        raise UnregisteredOutboundTypeError(f"{outbound_type.value}/{language}")
    return dict(language_entry)


def _check_variable_lengths(variables: list[str]) -> None:
    for variable in variables:
        if len(variable) > TEMPLATE_VARIABLE_MAX_LENGTH:
            raise TemplateVariableTooLongError(
                f"template variable of length {len(variable)} exceeds "
                f"{TEMPLATE_VARIABLE_MAX_LENGTH}"
            )


async def send_template_message(
    wa_client: WhatsApp,
    registry: dict[str, Any],
    *,
    to_wa_id: str,
    outbound_type: OutboundType,
    language: str,
    variables: list[str],
) -> SendResult:
    template = _resolve_template(registry, outbound_type, language)
    _check_variable_lengths(variables)

    params = [{"type": "body", "parameters": [{"type": "text", "text": v} for v in variables]}]
    try:
        sent = await wa_client.send_template(
            to=to_wa_id,
            name=template["name"],
            language=language,
            params=params,
        )
    except WhatsAppError as exc:
        if exc.is_transient is True:
            outcome = DeliveryOutcome.FAILED_TRANSIENT
        elif exc.is_transient is False:
            outcome = DeliveryOutcome.FAILED_PERMANENT
        else:
            outcome = DeliveryOutcome.FAILED_UNKNOWN
        return SendResult(outcome=outcome, error_code=exc.code, error_message=exc.message)
    return SendResult(outcome=DeliveryOutcome.SENT, wa_message_id=sent.id)


async def deliver_text_within_window_or_template(
    *,
    outbound: OutboundClient,
    wa_client: WhatsApp,
    registry: dict[str, Any],
    last_inbound_ts: float | None,
    to_wa_id: str,
    text: str,
    language: str,
    now: float | None = None,
) -> SendResult:
    """§4.2 / §6-F1 step 8: free-form within the 24h window; otherwise T1
    (msg_delivery) carries the confirmed content as its body variable."""
    if is_within_free_form_window(last_inbound_ts, now=now):
        return await outbound.send_text(to_wa_id, text)
    return await send_template_message(
        wa_client,
        registry,
        to_wa_id=to_wa_id,
        outbound_type=OutboundType.T1_MSG_DELIVERY,
        language=language,
        variables=[text],
    )


async def send_confirm_request_template(
    wa_client: WhatsApp,
    registry: dict[str, Any],
    *,
    to_wa_id: str,
    language: str,
    variables: list[str],
) -> SendResult:
    """T2 (confirm_request) outside the free-form window — the quick-
    reply buttons themselves live in the Meta-approved template, not in
    `params`, so this call shape matches T1's."""
    return await send_template_message(
        wa_client,
        registry,
        to_wa_id=to_wa_id,
        outbound_type=OutboundType.T2_CONFIRM_REQUEST,
        language=language,
        variables=variables,
    )


async def send_consent_onboarding_template(
    wa_client: WhatsApp,
    registry: dict[str, Any],
    *,
    to_wa_id: str,
    language: str,
    consent_text: str,
) -> SendResult:
    """T0 (consent_onboarding, §8 PDPA): a member's first-contact binding
    (worker.handlers.binding, E1-T09) carries this space's configured
    consent text as the template's body variable — a template, not
    send_text, so first contact complies with the active-messaging
    whitelist (G6 item 5) regardless of window state. Actually calling
    this from worker.handlers.binding is separate wiring work (that
    module, and the plumbing to hand it a raw WhatsApp client, aren't
    this task's directory) — this function is what that wiring will
    call.
    """
    return await send_template_message(
        wa_client,
        registry,
        to_wa_id=to_wa_id,
        outbound_type=OutboundType.T0_CONSENT_ONBOARDING,
        language=language,
        variables=[consent_text],
    )
