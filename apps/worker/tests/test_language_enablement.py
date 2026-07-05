"""tl / id language enablement (DEVELOPMENT_PLAN.md E6-T01, §D4): every
outbound template is registered in all four languages, TTS has a voice
per language, and the U2 few-shots load for tl/id — so an F1/F2 turn in
either language runs the whole pipeline without hitting an unregistered
template or an unmapped voice.
"""

from unittest.mock import AsyncMock

import pytest
from prompts import PromptLoader
from schemas.enums import OutboundType
from worker.channel.templates import load_template_registry, send_template_message
from worker.speech.azure_tts import VOICE_BY_LANGUAGE

_LANGUAGE_SET = ("zh", "en", "tl", "id")
_U2_TASKS = ("u2_issue_request", "u2_recognition", "u2_clarification")


@pytest.fixture
def registry() -> dict:
    return load_template_registry()


def test_every_template_registered_in_all_four_languages(registry: dict) -> None:
    for outbound_type in OutboundType:
        entry = registry[outbound_type.value]
        for lang in _LANGUAGE_SET:
            assert entry.get(lang) is not None, f"{outbound_type.value}/{lang} missing"
            assert entry[lang]["name"], f"{outbound_type.value}/{lang} has no template name"


def test_variable_count_consistent_across_languages(registry: dict) -> None:
    # A send is language-agnostic at the call site, so each language must
    # keep the same body-variable count.
    for outbound_type in OutboundType:
        entry = registry[outbound_type.value]
        counts = {entry[lang]["variables"] for lang in _LANGUAGE_SET}
        assert len(counts) == 1, f"{outbound_type.value} variable counts differ across languages"


def test_tts_voice_mapped_for_every_language() -> None:
    for lang in _LANGUAGE_SET:
        assert lang in VOICE_BY_LANGUAGE, f"no TTS voice for {lang}"
    assert VOICE_BY_LANGUAGE["tl"].startswith("fil-PH")
    assert VOICE_BY_LANGUAGE["id"].startswith("id-ID")


@pytest.mark.parametrize("lang", ["tl", "id"])
@pytest.mark.parametrize("task", _U2_TASKS)
def test_u2_fewshot_loads_for_tl_id(task: str, lang: str) -> None:
    assembled = PromptLoader().assemble(task_name=task, lang=lang, with_fewshot=True)
    # The few-shot section is present and language-appropriate.
    assert assembled.fewshot
    assert f"({lang})" in assembled.fewshot


@pytest.mark.parametrize("lang", ["tl", "id"])
async def test_template_send_resolves_for_tl_id(registry: dict, lang: str) -> None:
    wa = AsyncMock()
    wa.send_template.return_value.id = "wamid.x"
    result = await send_template_message(
        wa,
        registry,
        to_wa_id="123",
        outbound_type=OutboundType.T1_MSG_DELIVERY,
        language=lang,
        variables=["hello"],
    )
    assert result.wa_message_id == "wamid.x"
    _, kwargs = wa.send_template.await_args
    assert kwargs["name"] == f"msg_delivery_{lang}"
