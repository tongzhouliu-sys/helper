"""CSRF protection for state-changing Web requests (V1.1 §5: "状态变更请求
CSRF 令牌"). Double-submit-cookie: a random token is set as a *readable*
cookie at login; the SPA echoes it in the X-CSRF-Token header on every
mutating request, and the server checks header == cookie. A cross-site
attacker can't read the cookie to forge the matching header.
"""

import secrets

from fastapi import HTTPException, Request

CSRF_COOKIE_NAME = "web_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def require_csrf(request: Request) -> None:
    """Dependency for mutating Web endpoints: 403 unless the CSRF header is
    present and matches the CSRF cookie (constant-time compare)."""
    cookie = request.cookies.get(CSRF_COOKIE_NAME)
    header = request.headers.get(CSRF_HEADER_NAME)
    if not cookie or not header or not secrets.compare_digest(cookie, header):
        raise HTTPException(status_code=403, detail="CSRF token missing or invalid")
