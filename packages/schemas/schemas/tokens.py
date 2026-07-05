"""ConfirmationToken: the send-gate credential for deliver() (G6 item 1, §5.5).

`deliver(event, confirmation_token)` is the single outbound entry point;
a token is only ever issued by the confirm-button callback handler
(E2-T07) and is bound to (draft_id, member_id, time window <= 72h).
Any deliver() call without a valid, unexpired, untampered token must be
rejected — that check happens in E2-T08; this module only provides the
issue/verify primitives.
"""

import hashlib
import hmac
import time
from dataclasses import dataclass


class TokenError(Exception):
    """Base error for confirmation token issuance/verification failures."""


class TokenInvalidError(TokenError):
    """Malformed token, signature mismatch, or draft_id/member_id mismatch."""


class TokenExpiredError(TokenError):
    """Token signature is valid but the time window has elapsed."""


@dataclass(frozen=True)
class ConfirmationTokenClaims:
    draft_id: str
    member_id: str
    issued_at: int
    expires_at: int


class ConfirmationToken:
    """HMAC-SHA256 issuer/verifier bound to draft_id + member_id + a time window."""

    #: §5.5 item 1: the confirmation window must never exceed 72 hours.
    MAX_WINDOW_SECONDS = 72 * 3600

    _FIELD_SEP = "|"
    _SIG_SEP = "."

    def __init__(self, secret: str) -> None:
        if not secret:
            raise ValueError("secret must not be empty")
        self._secret = secret.encode("utf-8")

    def issue(
        self,
        draft_id: str,
        member_id: str,
        window_seconds: int,
        *,
        now: int | None = None,
    ) -> str:
        """Sign a token binding draft_id/member_id to a bounded validity window."""
        if not 0 < window_seconds <= self.MAX_WINDOW_SECONDS:
            raise ValueError(f"window_seconds must be in (0, {self.MAX_WINDOW_SECONDS}]")
        self._validate_identifier(draft_id, "draft_id")
        self._validate_identifier(member_id, "member_id")

        issued_at = now if now is not None else int(time.time())
        expires_at = issued_at + window_seconds
        payload = self._encode_payload(draft_id, member_id, issued_at, expires_at)
        signature = self._sign(payload)
        return f"{payload}{self._SIG_SEP}{signature}"

    def verify(
        self,
        token: str,
        *,
        draft_id: str,
        member_id: str,
        now: int | None = None,
    ) -> ConfirmationTokenClaims:
        """Verify signature, identity binding, and expiry. Raises on any failure."""
        try:
            payload, signature = token.rsplit(self._SIG_SEP, 1)
            token_draft_id, token_member_id, issued_part, expires_part = payload.split(
                self._FIELD_SEP
            )
            issued_at, expires_at = int(issued_part), int(expires_part)
        except (ValueError, AttributeError) as exc:
            raise TokenInvalidError("malformed token") from exc

        expected_signature = self._sign(payload)
        if not hmac.compare_digest(signature, expected_signature):
            raise TokenInvalidError("signature mismatch")

        if token_draft_id != draft_id or token_member_id != member_id:
            raise TokenInvalidError("token does not match draft_id/member_id")

        current = now if now is not None else int(time.time())
        if current < issued_at:
            raise TokenInvalidError("token not yet valid")
        if current > expires_at:
            raise TokenExpiredError("token expired")

        return ConfirmationTokenClaims(
            draft_id=token_draft_id,
            member_id=token_member_id,
            issued_at=issued_at,
            expires_at=expires_at,
        )

    def _encode_payload(
        self, draft_id: str, member_id: str, issued_at: int, expires_at: int
    ) -> str:
        return self._FIELD_SEP.join([draft_id, member_id, str(issued_at), str(expires_at)])

    def _sign(self, payload: str) -> str:
        return hmac.new(self._secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()

    @classmethod
    def _validate_identifier(cls, value: str, name: str) -> None:
        if not value or cls._FIELD_SEP in value or cls._SIG_SEP in value:
            raise ValueError(
                f"{name} must be non-empty and must not contain "
                f"'{cls._FIELD_SEP}' or '{cls._SIG_SEP}'"
            )
