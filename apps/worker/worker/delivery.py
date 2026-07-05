"""message_delivery bookkeeping (§3.2 row 16): one row per send attempt."""

import uuid
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncEngine

from worker.outbound import SendResult
from worker.tables import message_delivery


async def record_delivery(
    engine: AsyncEngine,
    *,
    space_id: UUID,
    event_id: UUID,
    result: SendResult,
    channel: str = "whatsapp",
    template_id: str | None = None,
) -> UUID:
    delivery_id = uuid.uuid4()
    now = datetime.now(UTC)
    async with engine.begin() as conn:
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
