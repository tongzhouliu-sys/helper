"""Confirmation-task response callback (§6-F1 steps 9-10, U4's dispatch
counterpart, E3-T04): a member's reply to an option/scenario confirmation
advances the confirmation_task, the communication_event it was raised
against, and — when it demonstrates correct understanding — the
consensus_state for the FKB entry it was raised for.

Read_receipt tasks have no interactive component to reply to (§3.3
"已读级": the WhatsApp read receipt itself is the confirmation) and are
out of this handler's reach — their eventual resolution is a message-
status webhook event, not a button/list reply, and isn't wired yet
(same gap noted in api.channel.parsing's docstring).
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from schemas.enums import ConsensusState, EventState
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from api.repositories.tables import communication_event, confirmation_task, consensus_state

logger = logging.getLogger(__name__)

#: §4.3 option strength's two fixed button ids (worker.orchestrator.
#: confirmation.OPTION_BUTTONS) — router.py routes these here instead of
#: to the inbox Stream, the same way DRAFT_CALLBACK_IDS routes to
#: callback.py.
CALLBACK_CONFIRM_UNDERSTOOD = "confirm_understood"
CALLBACK_CONFIRM_QUESTION = "confirm_question"
CONFIRMATION_OPTION_CALLBACK_IDS = frozenset(
    {CALLBACK_CONFIRM_UNDERSTOOD, CALLBACK_CONFIRM_QUESTION}
)


class NoActiveConfirmationTaskError(Exception):
    """No pending confirmation_task for this member — nothing for the
    button/list reply to resolve (e.g. it already timed out or was
    already answered)."""


def _understood_from_option_response(response_id: str) -> bool:
    return response_id == CALLBACK_CONFIRM_UNDERSTOOD


def _understood_from_scenario_response(response_id: str, payload: dict[str, Any]) -> bool:
    return response_id == payload.get("correct_option_id")


async def handle_confirmation_response(
    *,
    member_id: str,
    response_id: str,
    db_engine: AsyncEngine,
) -> dict[str, Any]:
    """Dispatches an option button reply or a scenario list reply against
    whichever confirmation_task is currently pending for this member.
    Raises NoActiveConfirmationTaskError if there isn't one.
    """
    member_uuid = uuid.UUID(member_id)
    now = datetime.now(UTC)

    async with db_engine.begin() as conn:
        task_row = (
            (
                await conn.execute(
                    select(confirmation_task)
                    .where(
                        confirmation_task.c.member_id == member_uuid,
                        confirmation_task.c.state == "pending",
                    )
                    .order_by(confirmation_task.c.created_at.desc())
                    .limit(1)
                )
            )
            .mappings()
            .first()
        )
        if task_row is None:
            raise NoActiveConfirmationTaskError(f"no pending confirmation_task for {member_id}")

        strength = task_row["strength"]
        if strength == "option":
            understood = _understood_from_option_response(response_id)
        elif strength == "scenario":
            understood = _understood_from_scenario_response(response_id, task_row["payload"])
        else:
            raise ValueError(f"confirmation_task {task_row['id']} has no reply path: {strength}")

        event_state = EventState.UNDERSTOOD if understood else EventState.RESPONDED
        task_state = "completed" if understood else "needs_followup"

        await conn.execute(
            confirmation_task.update()
            .where(confirmation_task.c.id == task_row["id"])
            .values(response={"response_id": response_id}, state=task_state, updated_at=now)
        )

        if task_row["event_id"] is not None:
            await conn.execute(
                communication_event.update()
                .where(communication_event.c.id == task_row["event_id"])
                .values(state=event_state.value)
            )

        if understood and task_row["entry_id"] is not None:
            await conn.execute(
                consensus_state.update()
                .where(
                    consensus_state.c.entry_id == task_row["entry_id"],
                    consensus_state.c.helper_member_id == member_uuid,
                )
                .values(
                    state=ConsensusState.UNDERSTOOD.value,
                    confirmed_at=now,
                    method=strength,
                    evidence_event_id=task_row["event_id"],
                    updated_at=now,
                )
            )

    logger.info(
        "confirmation_task %s resolved: member_id=%s strength=%s understood=%s",
        task_row["id"],
        member_id,
        strength,
        understood,
    )
    return {
        "task_id": str(task_row["id"]),
        "understood": understood,
        "event_state": event_state.value,
    }
