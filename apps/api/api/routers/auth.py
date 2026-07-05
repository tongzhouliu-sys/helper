"""Console login (§7.2): phone number + WhatsApp OTP. Whether or not
`wa_id` actually resolves to an owner is never revealed in the response
— same "don't confirm what exists" posture as the webhook's unknown-
number handling — so both endpoints return a generic ack/rejection
regardless of whether a code was actually issued.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from api.auth.otp import issue_otp, verify_otp
from api.auth.session import create_session
from api.channel.members import find_member_by_wa_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

#: Only owners get a console session — this is the employer's console
#: (§7.3), not a helper- or agency-facing surface.
CONSOLE_ROLE = "owner"

#: worker-side registration of this job (apps/worker isn't this task's
#: directory) is later work, same as every other api->worker handoff.
SEND_OTP_JOB_NAME = "send_otp_code"


class OtpRequest(BaseModel):
    wa_id: str


class OtpResponse(BaseModel):
    status: str = "sent"


class VerifyRequest(BaseModel):
    wa_id: str
    code: str


class VerifyResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


@router.post("/otp", response_model=OtpResponse)
async def request_otp(payload: OtpRequest, request: Request) -> OtpResponse:
    member_row = await find_member_by_wa_id(request.app.state.db_engine, payload.wa_id)
    if member_row is not None and member_row["role"] == CONSOLE_ROLE:
        code = await issue_otp(request.app.state.redis_main, payload.wa_id)
        await request.app.state.arq_pool.enqueue_job(
            SEND_OTP_JOB_NAME, wa_id=payload.wa_id, code=code
        )
    else:
        logger.info("OTP requested for non-owner or unknown wa_id=%s", payload.wa_id)
    return OtpResponse()


@router.post("/verify", response_model=VerifyResponse)
async def verify(payload: VerifyRequest, request: Request) -> VerifyResponse:
    member_row = await find_member_by_wa_id(request.app.state.db_engine, payload.wa_id)
    if member_row is None or member_row["role"] != CONSOLE_ROLE:
        raise HTTPException(status_code=401, detail="invalid credentials")

    ok = await verify_otp(request.app.state.redis_main, payload.wa_id, payload.code)
    if not ok:
        raise HTTPException(status_code=401, detail="invalid or expired code")

    token = await create_session(
        request.app.state.redis_main,
        member_id=UUID(str(member_row["id"])),
        space_id=UUID(str(member_row["space_id"])),
    )
    return VerifyResponse(access_token=token)
