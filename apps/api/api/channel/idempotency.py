"""Inbound idempotency: WhatsApp `message.id` dedup via Redis SETNX (§4.4, §2.3)."""

from redis.asyncio import Redis

IDEMPOTENCY_TTL_SECONDS = 24 * 3600
_KEY_PREFIX = "webhook:idem:"


async def claim_message_id(redis_main: Redis, message_id: str) -> bool:
    """Returns True the first time a message_id is seen, False on any replay."""
    claimed = await redis_main.set(
        f"{_KEY_PREFIX}{message_id}", "1", nx=True, ex=IDEMPOTENCY_TTL_SECONDS
    )
    return bool(claimed)
