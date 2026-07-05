"""message_delivery bookkeeping (§3.2 row 16): one row per send attempt."""

import uuid
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from worker.outbound import SendResult
from worker.tables import message_delivery


async def insert_message_delivery(
    conn: AsyncConnection,
    *,
    space_id: UUID,
    event_id: UUID,
    result: SendResult,
    channel: str = "whatsapp",
    template_id: str | None = None,
) -> UUID:
    """Same insert as record_delivery(), but against a connection the
    caller already holds open — for deliver() (E2-T08), which needs this
    row written in the *same* transaction as communication_event and
    event_content, not its own standalone one."""
    delivery_id = uuid.uuid4()
    now = datetime.now(UTC)
    await conn.execute(
        message_delivery.insert().values(
            id=delivery_id,
            space_id=space_id,
            event_id=event_id,
            channel=channel,
            wa_message_id=result.wa_message_id,
            template_id=template_id,
            status=result.db_status,
            ts=now,
            updated_at=now,
        )
    )
    return delivery_id


async def record_delivery(
    engine: AsyncEngine,
    *,
    space_id: UUID,
    event_id: UUID,
    result: SendResult,
    channel: str = "whatsapp",
    template_id: str | None = None,
) -> UUID:
    async with engine.begin() as conn:
        return await insert_message_delivery(
            conn,
            space_id=space_id,
            event_id=event_id,
            result=result,
            channel=channel,
            template_id=template_id,
        )
