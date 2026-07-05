"""httpOnly session cookies (V1.1 §5, P14): access + refresh are httpOnly /
Secure / SameSite=Lax, so JS can't read them and they don't ride cross-site
state-changing navigations; the CSRF cookie is readable (double-submit).
Secure is on everywhere except local dev / tests (which run over plain
http, where a Secure cookie would never come back).
"""

from fastapi import Response

from api.auth.csrf import CSRF_COOKIE_NAME
from api.auth.session import SESSION_TTL_SECONDS
from api.auth.web_session import REFRESH_TTL_SECONDS

ACCESS_COOKIE_NAME = "web_access"
REFRESH_COOKIE_NAME = "web_refresh"

#: The refresh cookie only ever needs to ride /auth calls (refresh, logout),
#: so scope it there rather than sending it on every API request.
REFRESH_COOKIE_PATH = "/auth"

_NON_SECURE_ENVIRONMENTS = frozenset({"development", "test"})


def is_secure_environment(environment: str) -> bool:
    return environment not in _NON_SECURE_ENVIRONMENTS


def set_session_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
    environment: str,
) -> None:
    secure = is_secure_environment(environment)
    response.set_cookie(
        ACCESS_COOKIE_NAME,
        access_token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=REFRESH_TTL_SECONDS,
        httponly=True,
        secure=secure,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
    )
    response.set_cookie(
        CSRF_COOKIE_NAME,
        csrf_token,
        max_age=SESSION_TTL_SECONDS,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookies(response: Response, *, environment: str) -> None:
    secure = is_secure_environment(environment)
    for name, path in (
        (ACCESS_COOKIE_NAME, "/"),
        (REFRESH_COOKIE_NAME, REFRESH_COOKIE_PATH),
        (CSRF_COOKIE_NAME, "/"),
    ):
        response.delete_cookie(name, path=path, secure=secure, samesite="lax")
