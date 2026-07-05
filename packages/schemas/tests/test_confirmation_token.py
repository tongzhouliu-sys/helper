import pytest
from schemas.tokens import ConfirmationToken, TokenExpiredError, TokenInvalidError


@pytest.fixture
def token_codec() -> ConfirmationToken:
    return ConfirmationToken(secret="test-hmac-secret")


def test_issue_then_verify_succeeds(token_codec: ConfirmationToken) -> None:
    token = token_codec.issue("draft-1", "member-1", window_seconds=3600, now=1_000)
    claims = token_codec.verify(token, draft_id="draft-1", member_id="member-1", now=1_500)
    assert claims.draft_id == "draft-1"
    assert claims.member_id == "member-1"
    assert claims.issued_at == 1_000
    assert claims.expires_at == 4_600


def test_verify_rejects_wrong_draft_id(token_codec: ConfirmationToken) -> None:
    token = token_codec.issue("draft-1", "member-1", window_seconds=3600, now=1_000)
    with pytest.raises(TokenInvalidError):
        token_codec.verify(token, draft_id="draft-2", member_id="member-1", now=1_500)


def test_verify_rejects_wrong_member_id(token_codec: ConfirmationToken) -> None:
    token = token_codec.issue("draft-1", "member-1", window_seconds=3600, now=1_000)
    with pytest.raises(TokenInvalidError):
        token_codec.verify(token, draft_id="draft-1", member_id="member-2", now=1_500)


def test_verify_rejects_expired_token(token_codec: ConfirmationToken) -> None:
    token = token_codec.issue("draft-1", "member-1", window_seconds=3600, now=1_000)
    with pytest.raises(TokenExpiredError):
        token_codec.verify(token, draft_id="draft-1", member_id="member-1", now=4_601)


def test_verify_rejects_tampered_payload(token_codec: ConfirmationToken) -> None:
    token = token_codec.issue("draft-1", "member-1", window_seconds=3600, now=1_000)
    payload, signature = token.rsplit(".", 1)
    tampered = payload.replace("draft-1", "draft-9") + "." + signature
    with pytest.raises(TokenInvalidError):
        token_codec.verify(tampered, draft_id="draft-9", member_id="member-1", now=1_500)


def test_verify_rejects_tampered_signature(token_codec: ConfirmationToken) -> None:
    token = token_codec.issue("draft-1", "member-1", window_seconds=3600, now=1_000)
    tampered = token[:-1] + ("0" if token[-1] != "0" else "1")
    with pytest.raises(TokenInvalidError):
        token_codec.verify(tampered, draft_id="draft-1", member_id="member-1", now=1_500)


def test_verify_rejects_malformed_token(token_codec: ConfirmationToken) -> None:
    with pytest.raises(TokenInvalidError):
        token_codec.verify("not-a-token", draft_id="draft-1", member_id="member-1")


def test_two_secrets_produce_incompatible_tokens() -> None:
    issuer = ConfirmationToken(secret="secret-a")
    other = ConfirmationToken(secret="secret-b")
    token = issuer.issue("draft-1", "member-1", window_seconds=3600, now=1_000)
    with pytest.raises(TokenInvalidError):
        other.verify(token, draft_id="draft-1", member_id="member-1", now=1_500)


def test_issue_rejects_window_beyond_72h(token_codec: ConfirmationToken) -> None:
    with pytest.raises(ValueError, match="window_seconds"):
        token_codec.issue("draft-1", "member-1", window_seconds=73 * 3600)


def test_issue_rejects_non_positive_window(token_codec: ConfirmationToken) -> None:
    with pytest.raises(ValueError, match="window_seconds"):
        token_codec.issue("draft-1", "member-1", window_seconds=0)


def test_issue_rejects_identifiers_with_separator_characters(
    token_codec: ConfirmationToken,
) -> None:
    with pytest.raises(ValueError, match="draft_id"):
        token_codec.issue("draft|1", "member-1", window_seconds=3600)
    with pytest.raises(ValueError, match="member_id"):
        token_codec.issue("draft-1", "member.1", window_seconds=3600)


def test_empty_secret_rejected() -> None:
    with pytest.raises(ValueError, match="secret"):
        ConfirmationToken(secret="")
