"""U4 confirmation task construction and dispatch (§5.1-U4, product 3.3
strength table, §4.3 interaction mapping): an FKB entry's level derives
its confirm_strength, which derives the interactive payload shape.
Scenario questions are drawn only from the entry's own canonical_text/
reason — never from any assessment of the member answering it (G3).

product 3.3 allows safety_redline either 复述级 (readback) or 情景题级
(scenario); this system narrows that to scenario only, matching tech
plan §4.3's own interaction-component mapping (safety_redline ->
interactive list message).
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from string import Template
from typing import Any
from uuid import UUID

from prompts import PromptLoader
from pydantic import BaseModel, ConfigDict, Field
from pywa.errors import WhatsAppError
from pywa.types import Button, Section, SectionList, SectionRow
from pywa_async import WhatsApp
from schemas.enums import ConfirmStrength, Level
from sqlalchemy.ext.asyncio import AsyncConnection

from worker.llm.client import GEN_LIGHT, LLMClient
from worker.outbound import DeliveryOutcome, SendResult
from worker.tables import confirmation_task

TASK_NAME = "u4_scenario_confirmation"

#: product 3.3's level <-> strength binding, narrowed per §4.3 (see
#: module docstring) — level=None (no matched FKB entry) gets the
#: cheapest strength rather than no confirmation at all.
LEVEL_TO_STRENGTH: dict[Level, ConfirmStrength] = {
    Level.SAFETY_REDLINE: ConfirmStrength.SCENARIO,
    Level.HARD_STANDARD: ConfirmStrength.OPTION,
    Level.PREFERENCE: ConfirmStrength.READ_RECEIPT,
}
DEFAULT_STRENGTH = ConfirmStrength.READ_RECEIPT

#: §4.3: option strength is a 2-button "明白 / 有疑问" reply — a fixed,
#: non-generated payload (unlike scenario, no LLM call is needed here).
OPTION_BUTTONS: list[dict[str, str]] = [
    {"id": "confirm_understood", "title": "明白"},
    {"id": "confirm_question", "title": "有疑问"},
]
OPTION_PROMPT_TEXT = "以上标准您是否已经明白？"

#: WhatsApp list messages cap at 10 rows.
MAX_SCENARIO_OPTIONS = 10


def strength_for_level(level: Level | None) -> ConfirmStrength:
    if level is None:
        return DEFAULT_STRENGTH
    return LEVEL_TO_STRENGTH.get(level, DEFAULT_STRENGTH)


class ScenarioOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str


class ScenarioQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    options: list[ScenarioOption] = Field(min_length=2, max_length=4)
    correct_option_id: str


async def generate_scenario_question(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    canonical_text: str,
    reason: str,
    language: str,
    space_id: str,
) -> ScenarioQuestion:
    assembled = prompt_loader.assemble(task_name=TASK_NAME, lang=language, with_fewshot=False)
    task_prompt = Template(assembled.task).safe_substitute(
        language=language, canonical_text=canonical_text, reason=reason
    )
    result = await llm_client.chat(
        model=GEN_LIGHT,
        messages=[
            {"role": "system", "content": assembled.system},
            {"role": "user", "content": task_prompt},
        ],
        space_id=space_id,
    )
    return ScenarioQuestion.model_validate_json(result.text)


def build_read_receipt_payload() -> dict[str, Any]:
    return {"type": "read_receipt"}


def build_option_payload() -> dict[str, Any]:
    return {"type": "option", "buttons": OPTION_BUTTONS}


def build_scenario_payload(scenario: ScenarioQuestion) -> dict[str, Any]:
    options = scenario.options[:MAX_SCENARIO_OPTIONS]
    return {
        "type": "scenario",
        "question": scenario.question,
        "options": [{"id": option.id, "title": option.title} for option in options],
        "correct_option_id": scenario.correct_option_id,
    }


async def build_confirmation_payload(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    level: Level | None,
    canonical_text: str,
    reason: str,
    language: str,
    space_id: str,
) -> tuple[ConfirmStrength, dict[str, Any]]:
    strength = strength_for_level(level)
    if strength is ConfirmStrength.READ_RECEIPT:
        return strength, build_read_receipt_payload()
    if strength is ConfirmStrength.OPTION:
        return strength, build_option_payload()

    scenario = await generate_scenario_question(
        llm_client,
        prompt_loader,
        canonical_text=canonical_text,
        reason=reason,
        language=language,
        space_id=space_id,
    )
    return strength, build_scenario_payload(scenario)


async def insert_confirmation_task(
    conn: AsyncConnection,
    *,
    space_id: UUID,
    member_id: UUID,
    event_id: UUID | None,
    entry_id: UUID | None,
    strength: ConfirmStrength,
    payload: dict[str, Any],
) -> UUID:
    task_id = uuid.uuid4()
    now = datetime.now(UTC)
    await conn.execute(
        confirmation_task.insert().values(
            id=task_id,
            space_id=space_id,
            member_id=member_id,
            event_id=event_id,
            entry_id=entry_id,
            strength=strength.value,
            payload=payload,
            state="pending",
            created_at=now,
            updated_at=now,
        )
    )
    return task_id


@dataclass(frozen=True)
class ConfirmationDispatchResult:
    task_id: UUID
    strength: ConfirmStrength
    send_result: SendResult | None


async def send_confirmation_task(
    wa_client: WhatsApp, to_wa_id: str, strength: ConfirmStrength, payload: dict[str, Any]
) -> SendResult | None:
    if strength is ConfirmStrength.READ_RECEIPT:
        # §3.3 "已读级": the WhatsApp read receipt on the delivered
        # message *is* the confirmation — nothing further to send.
        return None

    if strength is ConfirmStrength.OPTION:
        buttons = [Button(title=b["title"], callback_data=b["id"]) for b in payload["buttons"]]
        return await _send(wa_client, to_wa_id, OPTION_PROMPT_TEXT, buttons)

    if strength is ConfirmStrength.SCENARIO:
        rows = [
            SectionRow(title=option["title"], callback_data=option["id"])
            for option in payload["options"]
        ]
        section_list = SectionList(
            button_title="选择", sections=[Section(title="请选择", rows=rows)]
        )
        return await _send(wa_client, to_wa_id, payload["question"], section_list)

    raise ValueError(f"unhandled confirm_strength: {strength}")


async def _send(wa_client: WhatsApp, to_wa_id: str, text: str, buttons: Any) -> SendResult:
    try:
        sent = await wa_client.send_message(to=to_wa_id, text=text, buttons=buttons)
    except WhatsAppError as exc:
        if exc.is_transient is True:
            outcome = DeliveryOutcome.FAILED_TRANSIENT
        elif exc.is_transient is False:
            outcome = DeliveryOutcome.FAILED_PERMANENT
        else:
            outcome = DeliveryOutcome.FAILED_UNKNOWN
        return SendResult(outcome=outcome, error_code=exc.code, error_message=exc.message)
    return SendResult(outcome=DeliveryOutcome.SENT, wa_message_id=sent.id)


async def build_and_dispatch_confirmation_task(
    conn: AsyncConnection,
    wa_client: WhatsApp,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    space_id: UUID,
    member_id: UUID,
    to_wa_id: str,
    event_id: UUID | None,
    entry_id: UUID | None,
    level: Level | None,
    canonical_text: str,
    reason: str,
    language: str,
) -> ConfirmationDispatchResult:
    strength, payload = await build_confirmation_payload(
        llm_client,
        prompt_loader,
        level=level,
        canonical_text=canonical_text,
        reason=reason,
        language=language,
        space_id=str(space_id),
    )
    task_id = await insert_confirmation_task(
        conn,
        space_id=space_id,
        member_id=member_id,
        event_id=event_id,
        entry_id=entry_id,
        strength=strength,
        payload=payload,
    )
    send_result = await send_confirmation_task(wa_client, to_wa_id, strength, payload)
    return ConfirmationDispatchResult(task_id=task_id, strength=strength, send_result=send_result)
