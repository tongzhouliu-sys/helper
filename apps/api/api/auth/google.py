"""Google OAuth 2.0 sign-in support (web-only login path).

Flow:
  1. build_google_auth_url()  — produce redirect URL with a signed state token
  2. verify_google_state()    — validate state on callback to prevent CSRF
  3. exchange_google_code()   — exchange authorization code for user identity
  4. find_or_create_member_by_google_sub() — idempotent member provisioning

A Google-provisioned member has:
  - wa_id = NULL  (no WhatsApp — web-only until the user binds one)
  - google_sub = <Google's stable subject identifier>
  - member_channel: web=primary, whatsapp=off

All Google fields are optional in Settings; callers must check that
`settings.google_client_id` is set before invoking this module.
"""

import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from api.repositories.tables import household_space, member

logger = logging.getLogger(__name__)

#: Google endpoints
_GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
_GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"

#: State token max age (seconds) — the OAuth round-trip should complete well
#: within 10 minutes; an expired state forces a fresh login attempt.
_STATE_MAX_AGE = 10 * 60

#: Salt used with itsdangerous to namespace the state tokens.
_STATE_SALT = "google-oauth-state"

#: Default language for auto-provisioned spaces/members.
_DEFAULT_LANGUAGE = "zh"

#: Default channel rows written for a Google-provisioned member.
_GOOGLE_DEFAULT_CHANNELS = [
    {"channel": "web", "preference": "primary"},
    {"channel": "whatsapp", "preference": "off"},
]


@dataclass(frozen=True)
class GoogleUserInfo:
    sub: str  # stable Google user ID
    email: str
    name: str | None


# ---------------------------------------------------------------------------
# State / CSRF helpers
# ---------------------------------------------------------------------------


def _get_serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key, salt=_STATE_SALT)


def build_google_state(secret_key: str) -> str:
    """Generate a signed, time-limited state token to prevent CSRF."""
    nonce = secrets.token_urlsafe(16)
    return _get_serializer(secret_key).dumps(nonce)


def verify_google_state(state: str, secret_key: str) -> bool:
    """Return True iff the state token is valid and not expired."""
    try:
        _get_serializer(secret_key).loads(state, max_age=_STATE_MAX_AGE)
        return True
    except BadSignature:
        return False


def build_google_auth_url(
    state: str,
    *,
    client_id: str,
    redirect_uri: str,
) -> str:
    """Construct the Google OAuth 2.0 authorization redirect URL."""
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
        "prompt": "select_account",
        "state": state,
    }
    query = "&".join(f"{k}={v}" for k, v in params.items())
    return f"{_GOOGLE_AUTH_URL}?{query}"


# ---------------------------------------------------------------------------
# Token exchange + user-info fetch
# ---------------------------------------------------------------------------


async def exchange_google_code(
    code: str,
    *,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
) -> GoogleUserInfo:
    """Exchange the authorization code for an access token and fetch user info.

    Raises httpx.HTTPStatusError on non-2xx responses so the caller can convert
    these to HTTP 502 errors rather than crashing.
    """
    async with httpx.AsyncClient() as client:
        token_resp = await client.post(
            _GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        token_resp.raise_for_status()
        access_token = token_resp.json()["access_token"]

        userinfo_resp = await client.get(
            _GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        userinfo_resp.raise_for_status()
        data = userinfo_resp.json()

    return GoogleUserInfo(
        sub=data["sub"],
        email=data.get("email", ""),
        name=data.get("name"),
    )


# ---------------------------------------------------------------------------
# Member provisioning
# ---------------------------------------------------------------------------


async def find_or_create_member_by_google_sub(
    engine: AsyncEngine,
    google_user: GoogleUserInfo,
) -> dict[str, Any]:
    """Return (or create) the member record for this Google identity.

    If no member with this google_sub exists, automatically provisions:
      - a new household_space
      - an owner member (wa_id=NULL, google_sub=<sub>, status=active)
      - default member_channel rows (web=primary, whatsapp=off)

    Returns the member row as a plain dict so callers can read member_id /
    space_id without importing SQLAlchemy RowMapping internals.
    """
    now = datetime.now(UTC)

    async with engine.begin() as conn:
        # Try to find existing member by google_sub
        existing = (
            (
                await conn.execute(
                    text(
                        "SELECT id, space_id, role, preferred_language, wa_id, google_sub, status "
                        "FROM member WHERE google_sub = :sub"
                    ),
                    {"sub": google_user.sub},
                )
            )
            .mappings()
            .first()
        )

        if existing is not None:
            logger.info(
                "google_login: found existing member_id=%s for sub=%s",
                existing["id"],
                google_user.sub,
            )
            return dict(existing)

        # First-time sign-in: auto-provision space + owner + channels
        space_id = uuid.uuid4()
        member_id = uuid.uuid4()

        await conn.execute(
            household_space.insert().values(
                id=space_id,
                canonical_language=_DEFAULT_LANGUAGE,
                language_set=[_DEFAULT_LANGUAGE, "en"],
                config={},
                created_at=now,
                updated_at=now,
            )
        )

        await conn.execute(
            member.insert().values(
                id=member_id,
                space_id=space_id,
                role="owner",
                preferred_language=_DEFAULT_LANGUAGE,
                wa_id=None,  # no WhatsApp until the user binds one
                google_sub=google_user.sub,
                status="active",
                created_at=now,
                updated_at=now,
            )
        )

        # Default channel preferences: web=primary, whatsapp=off
        for ch in _GOOGLE_DEFAULT_CHANNELS:
            await conn.execute(
                text(
                    "INSERT INTO member_channel "
                    "(id, member_id, channel, preference, created_at, updated_at) "
                    "VALUES (:id, :member_id, :channel, :preference, :now, :now)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "member_id": str(member_id),
                    "channel": ch["channel"],
                    "preference": ch["preference"],
                    "now": now,
                },
            )

        logger.info(
            "google_login: provisioned new space_id=%s member_id=%s for email=%s",
            space_id,
            member_id,
            google_user.email,
        )
        return {
            "id": member_id,
            "space_id": space_id,
            "role": "owner",
            "preferred_language": _DEFAULT_LANGUAGE,
            "wa_id": None,
            "google_sub": google_user.sub,
            "status": "active",
        }
