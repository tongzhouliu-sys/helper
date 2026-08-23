"""WhatsApp number binding for Google-authenticated members.

An owner who logged in via Google can optionally bind their WhatsApp number
here.  Binding:
  1. Validates the wa_id is not already claimed by another member.
  2. Issues a 6-digit OTP via the worker's send_otp_code job (same mechanism
     as the original OTP login flow).
  3. On confirmation, writes wa_id to the member row and flips the member_channel
     rows to whatsapp=secondary, web=primary (web stays primary — the user
     chosen Google login, so web remains the main channel).

Routes (all require an active web session):
  POST /auth/wa-binding/request   — send OTP to the requested WhatsApp number
  POST /auth/wa-binding/confirm   — verify OTP and persist the binding
"""

import logging
import uuid
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncEngine

from api.auth.dependencies import get_current_web_member
from api.auth.otp import issue_otp, verify_otp
from api.auth.rate_limit import within_rate_limit
from api.auth.session import SessionData
from api.repositories.tables import audit_log, member

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/wa-binding", tags=["auth-wa-binding"])

SEND_OTP_JOB_NAME = "send_otp_code"
WA_BIND_OTP_PREFIX = "wa_bind_otp:"

WA_BIND_ACTION = "member_wa_id_bound"


class WaBindingRequest(BaseModel):
    wa_id: str


class WaBindingConfirm(BaseModel):
    wa_id: str
    code: str


class WaBindingResponse(BaseModel):
    status: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _wa_bind_rate_key(member_id: str) -> str:
    return f"wa_bind_rate:{member_id}"


async def _check_wa_id_available(engine: AsyncEngine, wa_id: str, exclude_member_id: UUID) -> bool:
    """Return True if the wa_id is not claimed by any other member."""
    async with engine.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT id FROM member WHERE wa_id = :wa_id AND id != :exclude"),
                {"wa_id": wa_id, "exclude": str(exclude_member_id)},
            )
        ).first()
    return row is None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.post("/request", response_model=WaBindingResponse)
async def request_wa_binding(
    payload: WaBindingRequest,
    request: Request,
    session: SessionData = Depends(get_current_web_member),
) -> WaBindingResponse:
    """Send a WhatsApp OTP to the requested number.

    Rate-limited to 5 attempts per member per 10 minutes (reuses the same
    Redis window as the OTP login rate limiter).
    """
    member_id = session["member_id"]

    # Rate limit per member
    ok = await within_rate_limit(request.app.state.redis_main, _wa_bind_rate_key(member_id))
    if not ok:
        raise HTTPException(status_code=429, detail="too many binding attempts, try again later")

    # Validate wa_id is not already taken
    available = await _check_wa_id_available(
        request.app.state.db_engine, payload.wa_id, UUID(member_id)
    )
    if not available:
        raise HTTPException(
            status_code=409,
            detail="This WhatsApp number is already linked to another account.",
        )

    # Issue an OTP — reuse the standard OTP store keyed by wa_id.
    # The worker's send_otp_code job will deliver it over WhatsApp.
    code = await issue_otp(request.app.state.redis_main, payload.wa_id)
    await request.app.state.arq_pool.enqueue_job(SEND_OTP_JOB_NAME, wa_id=payload.wa_id, code=code)
    logger.info("wa_binding: OTP issued for member_id=%s wa_id=%s", member_id, payload.wa_id)

    return WaBindingResponse(status="otp_sent")


@router.post("/confirm", response_model=WaBindingResponse)
async def confirm_wa_binding(
    payload: WaBindingConfirm,
    request: Request,
    session: SessionData = Depends(get_current_web_member),
) -> WaBindingResponse:
    """Verify the OTP and bind the WhatsApp number to the current member.

    On success:
      - Updates member.wa_id
      - Updates member_channel: whatsapp=secondary (web stays primary)
      - Writes an audit_log entry
    """
    member_id = session["member_id"]
    space_id = session["space_id"]

    # Verify the OTP (consumes it on match — replay-proof)
    ok = await verify_otp(request.app.state.redis_main, payload.wa_id, payload.code)
    if not ok:
        raise HTTPException(status_code=401, detail="Invalid or expired OTP.")

    # Double-check wa_id is still available (race condition guard)
    available = await _check_wa_id_available(
        request.app.state.db_engine, payload.wa_id, UUID(member_id)
    )
    if not available:
        raise HTTPException(
            status_code=409,
            detail="This WhatsApp number was just linked to another account.",
        )

    now = datetime.now(UTC)
    async with request.app.state.db_engine.begin() as conn:
        # Persist wa_id on the member row
        await conn.execute(
            update(member)
            .where(member.c.id == UUID(member_id))
            .values(wa_id=payload.wa_id, updated_at=now)
        )

        # Update channel preferences: add/update whatsapp=secondary
        # (web=primary remains — the user chose Google login, keep web primary)
        await conn.execute(
            text(
                """
                INSERT INTO member_channel
                (id, member_id, channel, preference, created_at, updated_at)
                VALUES (:id, :member_id, 'whatsapp', 'secondary', :now, :now)
                ON CONFLICT (member_id, channel)
                DO UPDATE SET preference = 'secondary', updated_at = :now
                """
            ),
            {
                "id": str(uuid.uuid4()),
                "member_id": member_id,
                "now": now,
            },
        )

        # Audit trail
        await conn.execute(
            audit_log.insert().values(
                id=uuid.uuid4(),
                space_id=UUID(space_id),
                actor=member_id,
                action=WA_BIND_ACTION,
                object_ref=payload.wa_id,
                ts=now,
            )
        )

    logger.info(
        "wa_binding: bound wa_id=%s to member_id=%s space_id=%s",
        payload.wa_id,
        member_id,
        space_id,
    )
    return WaBindingResponse(status="bound")
