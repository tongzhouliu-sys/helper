"""Web Push (VAPID) sender + subscription cleanup (V1.1 §6.5, E7-T11). The
push type is restricted to the closed RealtimeEventType enum (= the G6
active-messaging whitelist); a 410 Gone response prunes the dead
subscription. VAPID signing lives behind a PushProvider so it is swappable
and testable (same posture as StorageProvider / SpeechProvider); the real
provider imports pywebpush lazily so tests need only the stub.

`sse_present:{member_id}` is a presence key the SSE endpoint keeps alive
while a stream is open (apps/api/api/realtime/stream.py); the offline branch
only pushes when it is absent. The key format is a cross-process contract
with that module — keep them in sync.
"""

import json
import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from redis.asyncio import Redis
from schemas.enums import RealtimeEventType
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger(__name__)

_SSE_PRESENCE_PREFIX = "sse_present:"


def sse_presence_key(member_id: str) -> str:
    return f"{_SSE_PRESENCE_PREFIX}{member_id}"


async def is_online_sse(redis_main: Redis, member_id: str) -> bool:
    return bool(await redis_main.exists(sse_presence_key(member_id)))


class PushRejectedError(Exception):
    """Push refused because the type is outside the closed enum (whitelist)."""


class PushGone(Exception):
    """The push endpoint returned 410 Gone — the subscription is dead."""


@dataclass(frozen=True)
class VapidConfig:
    public_key: str
    private_key: str
    subject: str


def vapid_from_env() -> VapidConfig | None:
    pub = os.environ.get("VAPID_PUBLIC_KEY")
    priv = os.environ.get("VAPID_PRIVATE_KEY")
    subject = os.environ.get("VAPID_SUBJECT", "mailto:ops@example.com")
    if not pub or not priv:
        return None
    return VapidConfig(public_key=pub, private_key=priv, subject=subject)


class PushProvider(Protocol):
    async def send(self, *, endpoint: str, p256dh: str, auth: str, payload: str) -> None:
        """Deliver `payload` to one subscription; raise PushGone on 410."""
        ...


class PyWebPushProvider:
    """VAPID push via pywebpush (imported lazily so the stub path needs no
    dependency). Runs the blocking webpush call off the event loop."""

    def __init__(self, vapid: VapidConfig) -> None:
        self._vapid = vapid

    async def send(self, *, endpoint: str, p256dh: str, auth: str, payload: str) -> None:
        import asyncio

        from pywebpush import WebPushException, webpush  # type: ignore[import-untyped]

        def _send() -> None:
            try:
                webpush(
                    subscription_info={
                        "endpoint": endpoint,
                        "keys": {"p256dh": p256dh, "auth": auth},
                    },
                    data=payload,
                    vapid_private_key=self._vapid.private_key,
                    vapid_claims={"sub": self._vapid.subject},
                )
            except WebPushException as exc:
                if getattr(exc.response, "status_code", None) == 410:
                    raise PushGone(endpoint) from exc
                raise

        await asyncio.to_thread(_send)


@dataclass(frozen=True)
class _Subscription:
    id: UUID
    endpoint: str
    p256dh: str
    auth: str


async def _active_subscriptions(engine: AsyncEngine, member_id: str) -> list[_Subscription]:
    async with engine.connect() as conn:
        rows = (
            (
                await conn.execute(
                    text(
                        "SELECT id, endpoint, p256dh, auth FROM push_subscription "
                        "WHERE member_id = :member_id AND revoked_at IS NULL"
                    ),
                    {"member_id": UUID(member_id)},
                )
            )
            .mappings()
            .all()
        )
    return [
        _Subscription(id=r["id"], endpoint=r["endpoint"], p256dh=r["p256dh"], auth=r["auth"])
        for r in rows
    ]


async def _delete_subscription(engine: AsyncEngine, subscription_id: UUID) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text("DELETE FROM push_subscription WHERE id = :id"), {"id": subscription_id}
        )


class WebPushSender:
    def __init__(self, provider: PushProvider) -> None:
        self._provider = provider

    async def push_to_member(
        self,
        engine: AsyncEngine,
        member_id: str,
        *,
        event_type: RealtimeEventType | str,
        ref_id: str,
        ts: datetime | None = None,
    ) -> int:
        """Push to every active subscription of `member_id`. Returns the count
        delivered; 410-gone subscriptions are pruned. Raises PushRejectedError
        for a non-whitelisted type."""
        try:
            etype = RealtimeEventType(event_type)
        except ValueError as exc:
            logger.error("ALERT: web push refused, type=%r not in closed enum", event_type)
            raise PushRejectedError(f"{event_type!r} is not a RealtimeEventType") from exc

        payload = json.dumps(
            {"type": etype.value, "ref_id": ref_id, "ts": (ts or datetime.now(UTC)).isoformat()}
        )
        delivered = 0
        for sub in await _active_subscriptions(engine, member_id):
            try:
                await self._provider.send(
                    endpoint=sub.endpoint, p256dh=sub.p256dh, auth=sub.auth, payload=payload
                )
                delivered += 1
            except PushGone:
                await _delete_subscription(engine, sub.id)
                logger.info("pruned 410-gone push subscription id=%s", sub.id)
        return delivered


def build_web_push_sender() -> WebPushSender | None:
    """Construct the production sender from env VAPID keys, or None when Web
    Push isn't configured (the offline branch then simply doesn't fire)."""
    vapid = vapid_from_env()
    if vapid is None:
        logger.info("Web Push not configured (VAPID_* unset); offline push disabled")
        return None
    return WebPushSender(PyWebPushProvider(vapid))
