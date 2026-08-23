import pytest
from api.settings import Settings
from pydantic import ValidationError


def test_settings_loads_from_explicit_values(valid_settings_env: dict[str, str]) -> None:
    settings = Settings(_env_file=None, **valid_settings_env)  # type: ignore[call-arg]
    assert settings.database_url == valid_settings_env["DATABASE_URL"]
    assert settings.meta_verify_token == valid_settings_env["META_VERIFY_TOKEN"]
    assert settings.sentry_dsn is None
    assert settings.phone_encryption_key_id is None


def test_settings_raises_clearly_when_database_url_missing(
    monkeypatch: pytest.MonkeyPatch, valid_settings_env: dict[str, str]
) -> None:
    for key, value in valid_settings_env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_settings_raises_clearly_when_all_required_vars_missing(
    monkeypatch: pytest.MonkeyPatch, valid_settings_env: dict[str, str]
) -> None:
    for var in valid_settings_env:
        monkeypatch.delenv(var, raising=False)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)  # type: ignore[call-arg]

    message = str(exc_info.value)
    required_vars = [
        "DATABASE_URL",
        "REDIS_MAIN_URL",
        "REDIS_DRAFT_URL",
        "CONFIRMATION_TOKEN_SECRET",
        "MEDIA_HMAC_SECRET",
    ]
    for var in required_vars:
        assert var in message
