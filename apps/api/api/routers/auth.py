"""Unified login (§7.2 console OTP + V1.1 §5 Web auth). Two login methods —
phone + WhatsApp OTP, or a WhatsApp magic link — both establish a Web
session (httpOnly access + rotating refresh cookies, plus a double-submit
CSRF cookie). Whether a `wa_id` resolves to a real member is never revealed
(same "don't confirm what exists" posture as the webhook): OTP and magic-
link requests always return a generic ack, and both are rate-limited.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from api.auth.cookies import (
    REFRESH_COOKIE_NAME,
    clear_session_cookies,
    set_session_cookies,
)
from api.auth.csrf import generate_csrf_token, require_csrf
from api.auth.dependencies import get_current_web_member
from api.auth.magic_link import consume_magic_link, issue_magic_link
from api.auth.otp import issue_otp, verify_otp
from api.auth.rate_limit import within_rate_limit
from api.auth.session import SessionData
from api.auth.web_session import (
    WebSessionTokens,
    create_web_session,
    revoke_all_sessions,
    revoke_session,
    rotate_refresh,
)
from api.channel.members import find_member_by_wa_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

#: OTP is the employer console / workbench login (§7.3), owner only.
CONSOLE_ROLE = "owner"
#: The magic link is helper-first but serves both Web-facing roles; agency
#: has no Web identity (V1.1 §6.1) and never gets a session.
WEB_LOGIN_ROLES = frozenset({"owner", "helper"})

#: worker-side registration of these jobs (apps/worker isn't this task's
#: directory) is later work, same as every other api->worker handoff.
SEND_OTP_JOB_NAME = "send_otp_code"
SEND_MAGIC_LINK_JOB_NAME = "send_magic_link"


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


class MagicLinkRequest(BaseModel):
    wa_id: str


class MagicLinkAck(BaseModel):
    status: str = "sent"


class MagicLinkConsumeRequest(BaseModel):
    token: str


class SessionResponse(BaseModel):
    status: str = "ok"


async def _enforce_login_rate(request: Request, kind: str, wa_id: str) -> None:
    ok = await within_rate_limit(request.app.state.redis_main, f"login_rate:{kind}:{wa_id}")
    if not ok:
        raise HTTPException(status_code=429, detail="too many login attempts, try again later")


def _apply_session(request: Request, response: Response, tokens: WebSessionTokens) -> None:
    set_session_cookies(
        response,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        csrf_token=generate_csrf_token(),
        environment=request.app.state.settings.environment,
    )


@router.post("/otp", response_model=OtpResponse)
async def request_otp(payload: OtpRequest, request: Request) -> OtpResponse:
    await _enforce_login_rate(request, "otp", payload.wa_id)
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
async def verify(payload: VerifyRequest, request: Request, response: Response) -> VerifyResponse:
    member_row = await find_member_by_wa_id(request.app.state.db_engine, payload.wa_id)
    if member_row is None or member_row["role"] != CONSOLE_ROLE:
        raise HTTPException(status_code=401, detail="invalid credentials")

    ok = await verify_otp(request.app.state.redis_main, payload.wa_id, payload.code)
    if not ok:
        raise HTTPException(status_code=401, detail="invalid or expired code")

    tokens = await create_web_session(
        request.app.state.redis_main,
        request.app.state.db_engine,
        member_id=UUID(str(member_row["id"])),
        space_id=UUID(str(member_row["space_id"])),
    )
    _apply_session(request, response, tokens)
    # access_token is also returned for the bearer-based console flow (E4-T01).
    return VerifyResponse(access_token=tokens.access_token)


@router.post("/magic-link", response_model=MagicLinkAck)
async def request_magic_link(payload: MagicLinkRequest, request: Request) -> MagicLinkAck:
    await _enforce_login_rate(request, "magic", payload.wa_id)
    member_row = await find_member_by_wa_id(request.app.state.db_engine, payload.wa_id)
    if (
        member_row is not None
        and member_row["role"] in WEB_LOGIN_ROLES
        and member_row["status"] == "active"
    ):
        token = await issue_magic_link(request.app.state.redis_main, payload.wa_id)
        await request.app.state.arq_pool.enqueue_job(
            SEND_MAGIC_LINK_JOB_NAME, wa_id=payload.wa_id, token=token
        )
    else:
        logger.info("magic link requested for ineligible or unknown wa_id=%s", payload.wa_id)
    return MagicLinkAck()


@router.post("/magic-link/consume", response_model=SessionResponse)
async def consume_magic_link_endpoint(
    payload: MagicLinkConsumeRequest, request: Request, response: Response
) -> SessionResponse:
    wa_id = await consume_magic_link(request.app.state.redis_main, payload.token)
    if wa_id is None:
        raise HTTPException(status_code=401, detail="invalid or expired link")
    member_row = await find_member_by_wa_id(request.app.state.db_engine, wa_id)
    if (
        member_row is None
        or member_row["role"] not in WEB_LOGIN_ROLES
        or member_row["status"] != "active"
    ):
        raise HTTPException(status_code=401, detail="invalid credentials")

    tokens = await create_web_session(
        request.app.state.redis_main,
        request.app.state.db_engine,
        member_id=UUID(str(member_row["id"])),
        space_id=UUID(str(member_row["space_id"])),
    )
    _apply_session(request, response, tokens)
    return SessionResponse()


@router.post(
    "/session/refresh", response_model=SessionResponse, dependencies=[Depends(require_csrf)]
)
async def refresh_session(request: Request, response: Response) -> SessionResponse:
    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    tokens = (
        await rotate_refresh(
            request.app.state.redis_main, request.app.state.db_engine, refresh_token
        )
        if refresh_token
        else None
    )
    if tokens is None:
        clear_session_cookies(response, environment=request.app.state.settings.environment)
        raise HTTPException(status_code=401, detail="invalid or expired refresh token")
    _apply_session(request, response, tokens)
    return SessionResponse()


@router.post("/logout", response_model=SessionResponse, dependencies=[Depends(require_csrf)])
async def logout(request: Request, response: Response) -> SessionResponse:
    await revoke_session(
        request.app.state.redis_main,
        request.app.state.db_engine,
        refresh_token=request.cookies.get(REFRESH_COOKIE_NAME),
        access_token=request.cookies.get("web_access"),
    )
    clear_session_cookies(response, environment=request.app.state.settings.environment)
    return SessionResponse()


@router.post("/logout-all", response_model=SessionResponse, dependencies=[Depends(require_csrf)])
async def logout_all(
    request: Request, response: Response, member: SessionData = Depends(get_current_web_member)
) -> SessionResponse:
    await revoke_all_sessions(
        request.app.state.redis_main,
        request.app.state.db_engine,
        UUID(member["member_id"]),
    )
    clear_session_cookies(response, environment=request.app.state.settings.environment)
    return SessionResponse()
