"""Template registry acceptance case (DEVELOPMENT_PLAN.md E3-T07):
out-of-window delivery automatically uses T1, and an unregistered
outbound_type/language is refused with an alert log, not a silent send.
"""

import logging
import time
from unittest.mock import AsyncMock

import pytest
from schemas.enums import OutboundType
from worker.channel.templates import (
    DEFAULT_REGISTRY_PATH,
    FREE_FORM_WINDOW_SECONDS,
    TEMPLATE_VARIABLE_MAX_LENGTH,
    TemplateVariableTooLongError,
    UnregisteredOutboundTypeError,
    deliver_text_within_window_or_template,
    is_within_free_form_window,
    load_template_registry,
    send_confirm_request_template,
    send_consent_onboarding_template,
    send_template_message,
    validate_registry_matches_outbound_type_enum,
)
from worker.outbound import OutboundClient


@pytest.fixture
def registry() -> dict:
    return load_template_registry()


def test_registry_file_has_all_five_outbound_types(registry: dict) -> None:
    assert set(registry.keys()) == {member.value for member in OutboundType}


def test_registry_matches_outbound_type_enum(registry: dict) -> None:
    validate_registry_matches_outbound_type_enum(registry)  # no raise


def test_registry_with_missing_type_fails_validation(registry: dict) -> None:
    incomplete = dict(registry)
    del incomplete["sediment_proposal"]
    with pytest.raises(ValueError, match="do not match"):
        validate_registry_matches_outbound_type_enum(incomplete)


def test_registry_with_extra_type_fails_validation(registry: dict) -> None:
    extra = dict(registry)
    extra["not_a_real_type"] = {"zh": None, "en": None, "tl": None, "id": None}
    with pytest.raises(ValueError, match="do not match"):
        validate_registry_matches_outbound_type_enum(extra)


def test_tl_and_id_slots_are_filled(registry: dict) -> None:
    # E6-T01 enabled tl/id; every template now carries all four languages.
    for outbound_type_entry in registry.values():
        assert outbound_type_entry["tl"] is not None
        assert outbound_type_entry["id"] is not None


def test_registry_path_points_at_infra_templates() -> None:
    assert DEFAULT_REGISTRY_PATH.parts[-2:] == ("templates", "registry.yaml")


# --- 24h window ------------------------------------------------------------


def test_is_within_free_form_window_true_for_recent_inbound() -> None:
    now = time.time()
    assert is_within_free_form_window(now - 100, now=now) is True


def test_is_within_free_form_window_false_outside_24h() -> None:
    now = time.time()
    assert is_within_free_form_window(now - FREE_FORM_WINDOW_SECONDS - 1, now=now) is False


def test_is_within_free_form_window_false_when_never_seen() -> None:
    assert is_within_free_form_window(None) is False


# --- send-time enforcement ---------------------------------------------------


@pytest.fixture
def fake_wa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_message.return_value.id = "wamid.text-1"
    client.send_template.return_value.id = "wamid.template-1"
    return client


@pytest.fixture
def outbound(fake_wa_client: AsyncMock) -> OutboundClient:
    return OutboundClient(fake_wa_client)


async def test_delivery_is_free_form_when_within_window(
    registry: dict, outbound: OutboundClient, fake_wa_client: AsyncMock
) -> None:
    now = time.time()
    result = await deliver_text_within_window_or_template(
        outbound=outbound,
        wa_client=fake_wa_client,
        registry=registry,
        last_inbound_ts=now - 100,
        to_wa_id="6591234567",
        text="厨房台面还有油渍",
        language="zh",
        now=now,
    )

    assert result.wa_message_id == "wamid.text-1"
    fake_wa_client.send_message.assert_awaited_once()
    fake_wa_client.send_template.assert_not_called()


async def test_delivery_outside_window_automatically_uses_t1_with_stubbed_name_and_variables(
    registry: dict, outbound: OutboundClient, fake_wa_client: AsyncMock
) -> None:
    now = time.time()
    result = await deliver_text_within_window_or_template(
        outbound=outbound,
        wa_client=fake_wa_client,
        registry=registry,
        last_inbound_ts=now - FREE_FORM_WINDOW_SECONDS - 1,
        to_wa_id="6591234567",
        text="厨房台面还有油渍",
        language="zh",
        now=now,
    )

    assert result.wa_message_id == "wamid.template-1"
    fake_wa_client.send_message.assert_not_called()
    fake_wa_client.send_template.assert_awaited_once()
    sent = fake_wa_client.send_template.call_args.kwargs
    assert sent["name"] == "msg_delivery_zh"
    assert sent["language"] == "zh"
    assert sent["params"] == [
        {"type": "body", "parameters": [{"type": "text", "text": "厨房台面还有油渍"}]}
    ]


async def test_delivery_with_no_prior_inbound_uses_t1(
    registry: dict, outbound: OutboundClient, fake_wa_client: AsyncMock
) -> None:
    result = await deliver_text_within_window_or_template(
        outbound=outbound,
        wa_client=fake_wa_client,
        registry=registry,
        last_inbound_ts=None,
        to_wa_id="6591234567",
        text="hello",
        language="en",
    )
    assert result.wa_message_id == "wamid.template-1"
    assert fake_wa_client.send_template.call_args.kwargs["name"] == "msg_delivery_en"


async def test_unregistered_outbound_type_is_refused_and_alerts(
    fake_wa_client: AsyncMock, caplog: pytest.LogCaptureFixture
) -> None:
    incomplete_registry: dict = {
        "consent_onboarding": {"zh": {"name": "x", "variables": 1}},
        "msg_delivery": {"zh": {"name": "x", "variables": 1}},
        "confirm_request": {"zh": {"name": "x", "variables": 1}},
        "summary_notice": {"zh": {"name": "x", "variables": 1}},
        # sediment_proposal deliberately missing
    }

    with caplog.at_level(logging.ERROR), pytest.raises(UnregisteredOutboundTypeError):
        await send_template_message(
            fake_wa_client,
            incomplete_registry,
            to_wa_id="6591234567",
            outbound_type=OutboundType.T4_SEDIMENT_PROPOSAL,
            language="zh",
            variables=["x"],
        )

    fake_wa_client.send_template.assert_not_called()
    assert any("ALERT" in record.message for record in caplog.records)


async def test_unregistered_language_slot_is_refused_and_alerts(
    registry: dict, fake_wa_client: AsyncMock, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.ERROR), pytest.raises(UnregisteredOutboundTypeError):
        await send_template_message(
            fake_wa_client,
            registry,
            to_wa_id="6591234567",
            outbound_type=OutboundType.T1_MSG_DELIVERY,
            language="ja",  # not in the four-language set (§D4)
            variables=["x"],
        )

    fake_wa_client.send_template.assert_not_called()
    assert any("ALERT" in record.message for record in caplog.records)


async def test_oversized_variable_is_refused_before_sending(
    registry: dict, fake_wa_client: AsyncMock
) -> None:
    too_long = "x" * (TEMPLATE_VARIABLE_MAX_LENGTH + 1)
    with pytest.raises(TemplateVariableTooLongError):
        await send_template_message(
            fake_wa_client,
            registry,
            to_wa_id="6591234567",
            outbound_type=OutboundType.T1_MSG_DELIVERY,
            language="zh",
            variables=[too_long],
        )
    fake_wa_client.send_template.assert_not_called()


async def test_send_confirm_request_template_sends_t2(
    registry: dict, fake_wa_client: AsyncMock
) -> None:
    result = await send_confirm_request_template(
        fake_wa_client,
        registry,
        to_wa_id="6591234567",
        language="en",
        variables=["please confirm you understand"],
    )

    assert result.wa_message_id == "wamid.template-1"
    assert fake_wa_client.send_template.call_args.kwargs["name"] == "confirm_request_en"


async def test_send_consent_onboarding_template_sends_t0(
    registry: dict, fake_wa_client: AsyncMock
) -> None:
    result = await send_consent_onboarding_template(
        fake_wa_client,
        registry,
        to_wa_id="6591234567",
        language="zh",
        consent_text="欢迎加入，本号码将用于协调日常事务。",
    )

    assert result.wa_message_id == "wamid.template-1"
    sent = fake_wa_client.send_template.call_args.kwargs
    assert sent["name"] == "consent_onboarding_zh"
    consent_param = sent["params"][0]["parameters"][0]
    assert consent_param == {"type": "text", "text": "欢迎加入，本号码将用于协调日常事务。"}
