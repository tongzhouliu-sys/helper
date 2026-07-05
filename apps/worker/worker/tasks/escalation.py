"""Unread escalation (V1.1 §2.2, QW2). When deliver() routes web-primary,
the confirmed content sits in the recipient's Web inbox; if it stays unread
past a deadline, this补达s it over WhatsApp as a T1 (msg_delivery) — reusing
the existing whitelist, no new outbound_type.

Mechanism: register sets a Redis flag and enqueues a *deferred* arq job; any-
channel read (the Web read endpoint or a WhatsApp status webhook) enqueues
cancel, which deletes the flag; when the deferred job fires it sends T1 only
if the flag still exists, then records the whatsapp message_delivery so the
event reads consistently on both channels.

QW2 deadlines: safety_redline is forced to 15 minutes and is NOT space-
configurable; every other level defaults to 60 minutes, space-configurable
(household_space.config["unread_escalation_seconds"]) or disabled (≤0).
"""

import logging
from typing import Any
from uuid import UUID

from arq.connections import ArqRedis
from redis.asyncio import Redis
from schemas.enums import Level, OutboundType
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.channel.templates import send_template_message
from worker.delivery import insert_message_delivery

logger = logging.getLogger(__name__)

RUN_ESCALATION_JOB = "run_unread_escalation"
CANCEL_ESCALATION_JOB = "cancel_unread_escalation"

#: QW2: safety_redline is forced and unconfigurable; others default to 60 min.
SAFETY_REDLINE_TIMEOUT_SECONDS = 15 * 60
DEFAULT_TIMEOUT_SECONDS = 60 * 60

_FLAG_PREFIX = "unread_escalation:"
_SPACE_CONFIG_KEY = "unread_escalation_seconds"
#: keep the flag a bit past the deadline so a late-firing job still sees it.
_FLAG_GRACE_SECONDS = 5 * 60


def _flag_key(event_id: str, member_id: str) -> str:
    return f"{_FLAG_PREFIX}{event_id}:{member_id}"


def escalation_timeout_seconds(
    level: str | Level | None, space_config: dict[str, Any] | None
) -> int | None:
    """Delay before补达, or None if escalation is disabled for this level.
    safety_redline ignores space_config entirely (QW2)."""
    level_value = level.value if isinstance(level, Level) else level
    if level_value == Level.SAFETY_REDLINE.value:
        return SAFETY_REDLINE_TIMEOUT_SECONDS
    configured = (space_config or {}).get(_SPACE_CONFIG_KEY, DEFAULT_TIMEOUT_SECONDS)
    if configured is None or int(configured) <= 0:
        return None  # disabled for non-redline levels
    return int(configured)


async def register_unread_escalation(
    arq_redis: ArqRedis,
    *,
    event_id: str,
    member_id: str,
    wa_id: str,
    language: str,
    text_body: str,
    space_id: str,
    level: str | Level | None,
    space_config: dict[str, Any] | None,
) -> bool:
    """Register the delayed补达. Returns False (nothing registered) when
    escalation is disabled for this level."""
    timeout = escalation_timeout_seconds(level, space_config)
    if timeout is None:
        return False
    await arq_redis.set(_flag_key(event_id, member_id), "pending", ex=timeout + _FLAG_GRACE_SECONDS)
    await arq_redis.enqueue_job(
        RUN_ESCALATION_JOB,
        event_id=event_id,
        member_id=member_id,
        wa_id=wa_id,
        language=language,
        text_body=text_body,
        space_id=space_id,
        _defer_by=timeout,
    )
    logger.info(
        "unread escalation registered event_id=%s member_id=%s in %ss", event_id, member_id, timeout
    )
    return True


async def cancel_unread_escalation(ctx: dict[str, Any], *, event_id: str, member_id: str) -> None:
    """arq job: any-channel read cancels the pending补达 by dropping the flag."""
    await _delete_flag(ctx["redis"], event_id=event_id, member_id=member_id)


async def _delete_flag(redis_main: Redis, *, event_id: str, member_id: str) -> None:
    await redis_main.delete(_flag_key(event_id, member_id))


async def run_unread_escalation(
    ctx: dict[str, Any],
    *,
    event_id: str,
    member_id: str,
    wa_id: str,
    language: str,
    text_body: str,
    space_id: str,
) -> None:
    """arq deferred job: T1补达 iff the event is still unread (flag present)."""
    redis_main: Redis = ctx["redis"]
    if not await redis_main.exists(_flag_key(event_id, member_id)):
        logger.info("unread escalation skipped (read/cancelled) event_id=%s", event_id)
        return

    result = await send_template_message(
        ctx["wa_client"],
        ctx["template_registry"],
        to_wa_id=wa_id,
        outbound_type=OutboundType.T1_MSG_DELIVERY,
        language=language,
        variables=[text_body],
    )
    engine: AsyncEngine = ctx["db_engine"]
    async with engine.begin() as conn:
        await insert_message_delivery(
            conn,
            space_id=UUID(space_id),
            event_id=UUID(event_id),
            result=result,
            channel="whatsapp",
            template_id=OutboundType.T1_MSG_DELIVERY.value,
        )
    await _delete_flag(redis_main, event_id=event_id, member_id=member_id)
    logger.info("unread escalation fired T1补达 event_id=%s member_id=%s", event_id, member_id)


async def load_space_escalation_config(engine: AsyncEngine, space_id: str) -> dict[str, Any]:
    async with engine.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT config FROM household_space WHERE id = :id"), {"id": UUID(space_id)}
            )
        ).first()
    config: dict[str, Any] = row[0] if row is not None and row[0] else {}
    return config
