"""Google OAuth 2.0 login routes.

GET  /auth/google          — redirect to Google's consent page
GET  /auth/google/callback — receive code, establish session, redirect to frontend

Both routes are no-ops (503) when Google OAuth credentials are not configured,
so a WhatsApp-only deployment doesn't need to set GOOGLE_CLIENT_ID etc.
"""

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from api.auth.cookies import set_session_cookies
from api.auth.csrf import generate_csrf_token
from api.auth.google import (
    GoogleUserInfo,
    build_google_auth_url,
    build_google_state,
    exchange_google_code,
    find_or_create_member_by_google_sub,
    verify_google_state,
)
from api.auth.web_session import create_web_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/google", tags=["auth-google"])

#: HMAC key source: reuse CONFIRMATION_TOKEN_SECRET to avoid a new env var.
#: It's a different salt/serialiser so the domains can't cross.
_STATE_SECRET_KEY = "google-state"


def _require_google_config(request: Request) -> None:
    """Raise 503 if Google OAuth is not configured for this deployment."""
    s = request.app.state.settings
    if not all([s.google_client_id, s.google_client_secret, s.google_redirect_uri]):
        raise HTTPException(
            status_code=503,
            detail="Google login is not configured for this deployment.",
        )


@router.get("")
async def google_login(request: Request) -> RedirectResponse:
    """Redirect the browser to Google's consent screen."""
    _require_google_config(request)
    settings = request.app.state.settings

    # Use CONFIRMATION_TOKEN_SECRET as the signing key for state tokens.
    state = build_google_state(settings.confirmation_token_secret)
    url = build_google_auth_url(
        state,
        client_id=settings.google_client_id,
        redirect_uri=settings.google_redirect_uri,
    )
    return RedirectResponse(url=url, status_code=302)


@router.get("/callback")
async def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Handle Google's authorization callback.

    On success: create a web session and redirect the frontend to
      APP_ORIGIN/auth/callback?token=<access_token>
    On any failure: redirect to APP_ORIGIN/login?error=<reason>
    """
    settings = request.app.state.settings
    _require_google_config(request)

    app_origin = settings.app_origin or ""
    login_url = f"{app_origin}/login"
    callback_url = f"{app_origin}/auth/callback"

    # ── User denied consent ────────────────────────────────────────────────
    if error:
        logger.warning("google_callback: user denied consent or error=%s", error)
        return RedirectResponse(
            url=f"{login_url}?{urlencode({'error': 'google_denied'})}",
            status_code=302,
        )

    # ── CSRF state check ───────────────────────────────────────────────────
    if not state or not verify_google_state(state, settings.confirmation_token_secret):
        logger.warning("google_callback: invalid or expired state token")
        return RedirectResponse(
            url=f"{login_url}?{urlencode({'error': 'invalid_state'})}",
            status_code=302,
        )

    # ── Missing code ───────────────────────────────────────────────────────
    if not code:
        return RedirectResponse(
            url=f"{login_url}?{urlencode({'error': 'no_code'})}",
            status_code=302,
        )

    # ── Exchange code for user info ────────────────────────────────────────
    try:
        google_user: GoogleUserInfo = await exchange_google_code(
            code,
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            redirect_uri=settings.google_redirect_uri,
        )
    except Exception as exc:
        logger.error("google_callback: token exchange failed: %s", exc)
        return RedirectResponse(
            url=f"{login_url}?{urlencode({'error': 'token_exchange_failed'})}",
            status_code=302,
        )

    # ── Find or provision member ───────────────────────────────────────────
    try:
        member_row = await find_or_create_member_by_google_sub(
            request.app.state.db_engine, google_user
        )
    except Exception as exc:
        logger.error("google_callback: member provisioning failed: %s", exc)
        return RedirectResponse(
            url=f"{login_url}?{urlencode({'error': 'provisioning_failed'})}",
            status_code=302,
        )

    # ── Create web session ─────────────────────────────────────────────────
    from uuid import UUID  # local import to keep module-level deps minimal

    tokens = await create_web_session(
        request.app.state.redis_main,
        request.app.state.db_engine,
        member_id=UUID(str(member_row["id"])),
        space_id=UUID(str(member_row["space_id"])),
    )

    logger.info(
        "google_callback: session created for member_id=%s space_id=%s",
        member_row["id"],
        member_row["space_id"],
    )

    # Redirect to the frontend callback page with the access token in the URL.
    # The frontend page reads the token, stores it, and navigates to /audit.
    redirect_target = f"{callback_url}?{urlencode({'token': tokens.access_token})}"
    response = RedirectResponse(url=redirect_target, status_code=302)

    # Also set the httpOnly refresh cookie so the session can be silently renewed.
    set_session_cookies(
        response,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        csrf_token=generate_csrf_token(),
        environment=settings.environment,
    )
    return response
