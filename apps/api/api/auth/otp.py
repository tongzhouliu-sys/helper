"""Console OTP login, step 1 (§7.2 "POST /auth/otp · POST /auth/verify"):
a random 6-digit code, stored against the requesting wa_id with a short
TTL, delivered over WhatsApp by a worker job this endpoint only enqueues
(apps/worker isn't this task's directory — registering that job is
later work, same as every other api->worker handoff in this codebase).
Verifying consumes the code outright so it can never be replayed.
"""

import secrets

from redis.asyncio import Redis

OTP_TTL_SECONDS = 5 * 60
_OTP_KEY_PREFIX = "console_otp:"
_CODE_LENGTH = 6


def _otp_key(wa_id: str) -> str:
    return f"{_OTP_KEY_PREFIX}{wa_id}"


def generate_otp_code() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(_CODE_LENGTH))


async def issue_otp(redis_main: Redis, wa_id: str, *, ttl_seconds: int = OTP_TTL_SECONDS) -> str:
    code = generate_otp_code()
    await redis_main.set(_otp_key(wa_id), code, ex=ttl_seconds)
    return code


async def verify_otp(redis_main: Redis, wa_id: str, code: str) -> bool:
    """Checks the code and consumes it (deletes on match) so a leaked or
    reused code can't be replayed for a second session."""
    key = _otp_key(wa_id)
    stored = await redis_main.get(key)
    if stored is None:
        return False
    stored_code = stored.decode() if isinstance(stored, bytes) else stored
    if not secrets.compare_digest(stored_code, code):
        return False
    await redis_main.delete(key)
    return True
