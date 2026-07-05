"""WebPort (V1.1 §2.1/§2.2): the Web channel's "delivery" is visibility +
notification, not a second copy of the content (which already lives in
event_content). It records a message_delivery(channel='web') row inside
deliver()'s transaction and, after commit, publishes an `event.delivered`
realtime message to the recipient (SSE now; the offline Web Push branch is
E7-T11). It shares deliver()'s one send gate — there is no second outbound
path for confirmed content.
"""

from uuid import UUID

from redis.asyncio import Redis
from schemas.enums import Channel, RealtimeEventType
from sqlalchemy.ext.asyncio import AsyncConnection

from worker.channel.port import DeliveryOutcome, SendResult
from worker.delivery import insert_message_delivery
from worker.realtime.publisher import publish_realtime


class WebPort:
    def __init__(self, redis_main: Redis) -> None:
        self._redis = redis_main

    async def record_delivery(
        self, conn: AsyncConnection, *, space_id: UUID, event_id: UUID
    ) -> UUID:
        """message_delivery(channel='web', status='sent') in the caller's
        transaction — the Web delivery record for this event."""
        return await insert_message_delivery(
            conn,
            space_id=space_id,
            event_id=event_id,
            result=SendResult(outcome=DeliveryOutcome.SENT),
            channel=Channel.WEB.value,
        )

    async def publish_delivered(self, *, member_id: UUID, event_id: UUID) -> None:
        """Post-commit realtime notify (event.delivered → the recipient's
        SSE stream / Web Push), pointing at the event to refetch."""
        await publish_realtime(
            self._redis,
            member_id=str(member_id),
            event_type=RealtimeEventType.EVENT_DELIVERED,
            ref_id=str(event_id),
        )
