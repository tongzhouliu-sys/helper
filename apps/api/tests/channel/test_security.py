import hashlib
import hmac

from api.channel.security import verify_signature


def _sign(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def test_verify_signature_accepts_correctly_signed_body() -> None:
    body = b'{"hello": "world"}'
    header = _sign(body, "app-secret")
    assert verify_signature(body, header, "app-secret") is True


def test_verify_signature_rejects_wrong_secret() -> None:
    body = b'{"hello": "world"}'
    header = _sign(body, "wrong-secret")
    assert verify_signature(body, header, "app-secret") is False


def test_verify_signature_rejects_tampered_body() -> None:
    header = _sign(b'{"hello": "world"}', "app-secret")
    assert verify_signature(b'{"hello": "tampered"}', header, "app-secret") is False


def test_verify_signature_rejects_missing_header() -> None:
    assert verify_signature(b"{}", None, "app-secret") is False


def test_verify_signature_rejects_malformed_header() -> None:
    assert verify_signature(b"{}", "not-a-valid-signature", "app-secret") is False
