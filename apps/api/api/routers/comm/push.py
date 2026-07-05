"""Web Push subscription management (V1.1 §4, §6.5, E7-T11). POST registers a
browser VAPID subscription; DELETE revokes one. Cookie-authenticated and
CSRF-protected. Sending pushes (and 410 cleanup) is the worker's job
(worker.channel.push); this router only stores the subscription.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from schemas.comm import PushSubscriptionRequest
from sqlalchemy import text

from api.auth.csrf import require_csrf
from api.auth.dependencies import get_current_web_member
from api.auth.session import SessionData

router = APIRouter(prefix="/push", tags=["push"])


class SubscriptionAck(BaseModel):
    id: str


@router.post("/subscriptions", response_model=SubscriptionAck, dependencies=[Depends(require_csrf)])
async def create_subscription(
    payload: PushSubscriptionRequest,
    request: Request,
    member: SessionData = Depends(get_current_web_member),
) -> SubscriptionAck:
    subscription_id = uuid.uuid4()
    async with request.app.state.db_engine.begin() as conn:
        # one row per (member, endpoint): re-subscribing refreshes the keys.
        await conn.execute(
            text(
                "INSERT INTO push_subscription (id, member_id, endpoint, p256dh, auth, ua) "
                "VALUES (:id, :member_id, :endpoint, :p256dh, :auth, :ua) "
                "ON CONFLICT (member_id, endpoint) DO UPDATE SET "
                "p256dh = EXCLUDED.p256dh, auth = EXCLUDED.auth, ua = EXCLUDED.ua, "
                "revoked_at = NULL"
            ),
            {
                "id": subscription_id,
                "member_id": uuid.UUID(member["member_id"]),
                "endpoint": payload.endpoint,
                "p256dh": payload.keys.p256dh,
                "auth": payload.keys.auth,
                "ua": payload.ua,
            },
        )
    return SubscriptionAck(id=str(subscription_id))


@router.delete(
    "/subscriptions/{subscription_id}", status_code=204, dependencies=[Depends(require_csrf)]
)
async def delete_subscription(
    subscription_id: str,
    request: Request,
    member: SessionData = Depends(get_current_web_member),
) -> None:
    async with request.app.state.db_engine.begin() as conn:
        result = await conn.execute(
            text("DELETE FROM push_subscription WHERE id = :id AND member_id = :member_id"),
            {"id": uuid.UUID(subscription_id), "member_id": uuid.UUID(member["member_id"])},
        )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="no such subscription")
