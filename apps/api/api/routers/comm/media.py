"""Browser media direct-upload presigning (V1.1 §4): POST
/media/voice-upload-url and /media/image-upload-url hand the SPA a short-TTL
(≤10 min) presigned upload target plus a signed `media_ref` that later
identifies the object. The bytes go straight to object storage — the API
never proxies them. The 24h draft-media cleanup rule (E6-T05) applies to the
`drafts/` prefix these keys use.

The `media_ref` is an HMAC token binding (key, kind, member, expiry), so a
stale reference is refused at consume time (E7-T08) — the E7-T07 acceptance
"过期预签名上传被拒". In production the presigned `upload_url` is produced by
the Aliyun OSS SDK at deploy time (same swap point as the OSS
StorageProvider); dev/test returns a deterministic placeholder URL.
"""

import base64
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from api.auth.dependencies import get_current_web_member
from api.auth.session import SessionData

router = APIRouter(prefix="/media", tags=["comm-media"])

#: V1.1 §4: presigned upload TTL is short (≤10 minutes).
MAX_TTL_SECONDS = 10 * 60

#: Placeholder object-store host for dev/test; production returns the real
#: OSS presigned PUT URL.
_UPLOAD_URL_BASE = "https://oss-presigned.local"

_EXT_BY_KIND = {"voice": "webm", "image": "jpg"}


class MediaRefError(Exception):
    """A media_ref is malformed, tampered, or past its expiry."""


@dataclass(frozen=True)
class MediaClaims:
    key: str
    kind: str
    member_id: str
    expires_at: int


class MediaPresigner:
    """HMAC issuer/verifier for upload references (mirrors ConfirmationToken,
    E1-T03). The signed reference is what the worker verifies before pulling
    the object for ASR / attachment."""

    _SIG_SEP = "."

    def __init__(self, secret: str) -> None:
        if not secret:
            raise ValueError("secret must not be empty")
        self._secret = secret.encode("utf-8")

    def issue(
        self,
        *,
        kind: str,
        member_id: str,
        now: int | None = None,
        ttl_seconds: int = MAX_TTL_SECONDS,
    ) -> tuple[str, str, int]:
        if not 0 < ttl_seconds <= MAX_TTL_SECONDS:
            raise ValueError(f"ttl_seconds must be in (0, {MAX_TTL_SECONDS}]")
        ext = _EXT_BY_KIND.get(kind, "bin")
        issued_at = now if now is not None else int(time.time())
        expires_at = issued_at + ttl_seconds
        key = f"drafts/{member_id}/{secrets.token_urlsafe(8)}.{ext}"
        media_ref = self._sign_ref(key, kind, member_id, expires_at)
        return key, media_ref, expires_at

    def verify(self, media_ref: str, *, now: int | None = None) -> MediaClaims:
        try:
            encoded, signature = media_ref.rsplit(self._SIG_SEP, 1)
            payload = base64.urlsafe_b64decode(encoded.encode("ascii")).decode("utf-8")
            key, kind, member_id, expires_part = payload.split("|")
            expires_at = int(expires_part)
        except (ValueError, AttributeError) as exc:
            raise MediaRefError("malformed media_ref") from exc
        if not hmac.compare_digest(signature, self._sign(payload)):
            raise MediaRefError("signature mismatch")
        current = now if now is not None else int(time.time())
        if current > expires_at:
            raise MediaRefError("media_ref expired")
        return MediaClaims(key=key, kind=kind, member_id=member_id, expires_at=expires_at)

    def _sign_ref(self, key: str, kind: str, member_id: str, expires_at: int) -> str:
        payload = "|".join([key, kind, member_id, str(expires_at)])
        encoded = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")
        return f"{encoded}{self._SIG_SEP}{self._sign(payload)}"

    def _sign(self, payload: str) -> str:
        return hmac.new(self._secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()


class PresignedUploadResponse(BaseModel):
    upload_url: str
    media_ref: str
    key: str
    expires_at: int


def _presigner(request: Request) -> MediaPresigner:
    return MediaPresigner(request.app.state.settings.confirmation_token_secret)


def _presign(request: Request, *, kind: str, member_id: str) -> PresignedUploadResponse:
    key, media_ref, expires_at = _presigner(request).issue(kind=kind, member_id=member_id)
    return PresignedUploadResponse(
        upload_url=f"{_UPLOAD_URL_BASE}/{key}",
        media_ref=media_ref,
        key=key,
        expires_at=expires_at,
    )


@router.post("/voice-upload-url", response_model=PresignedUploadResponse)
async def voice_upload_url(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> PresignedUploadResponse:
    return _presign(request, kind="voice", member_id=member["member_id"])


@router.post("/image-upload-url", response_model=PresignedUploadResponse)
async def image_upload_url(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> PresignedUploadResponse:
    return _presign(request, kind="image", member_id=member["member_id"])
