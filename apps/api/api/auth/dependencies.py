"""FastAPI dependency gating every console route behind a valid session
(§7.2): missing/invalid/expired bearer token is a 401, not a silent
anonymous fallback — there is no console route that's meant to be
reachable without one (the OTP request/verify endpoints are the only
exceptions, and they don't use this dependency).
"""

from fastapi import Header, HTTPException, Request

from api.auth.session import SessionData, get_session

AUTH_SCHEME_PREFIX = "Bearer "


async def get_current_member(
    request: Request, authorization: str | None = Header(default=None)
) -> SessionData:
    if authorization is None or not authorization.startswith(AUTH_SCHEME_PREFIX):
        raise HTTPException(status_code=401, detail="missing bearer token")

    token = authorization.removeprefix(AUTH_SCHEME_PREFIX)
    session = await get_session(request.app.state.redis_main, token)
    if session is None:
        raise HTTPException(status_code=401, detail="invalid or expired session")
    return session
