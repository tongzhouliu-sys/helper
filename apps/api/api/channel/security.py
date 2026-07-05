"""Webhook signature verification (§4.1, §4.4)."""

import hashlib
import hmac

SIGNATURE_HEADER = "x-hub-signature-256"
_PREFIX = "sha256="


def verify_signature(body: bytes, signature_header: str | None, app_secret: str) -> bool:
    """Verify Meta's X-Hub-Signature-256 header against the raw request body.

    Must run against the raw, unparsed body — computing the digest over a
    re-serialized JSON object can silently disagree with Meta's digest over
    whitespace/key-order differences.
    """
    if not signature_header or not signature_header.startswith(_PREFIX):
        return False

    provided_digest = signature_header[len(_PREFIX) :]
    expected_digest = hmac.new(app_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided_digest, expected_digest)
