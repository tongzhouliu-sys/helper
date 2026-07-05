import pytest
from api.settings import Settings
from pydantic import ValidationError


def test_settings_loads_from_explicit_values() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL="postgresql+psycopg://u:p@localhost/db",
        REDIS_MAIN_URL="redis://localhost:6379/0",
        REDIS_DRAFT_URL="redis://localhost:6380/0",
    )
    assert settings.database_url == "postgresql+psycopg://u:p@localhost/db"
    assert settings.sentry_dsn is None
    assert settings.phone_encryption_key_id is None


def test_settings_raises_clearly_when_database_url_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("REDIS_MAIN_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("REDIS_DRAFT_URL", "redis://localhost:6380/0")

    with pytest.raises(ValidationError, match="DATABASE_URL"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_settings_raises_clearly_when_all_required_vars_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for var in ("DATABASE_URL", "REDIS_MAIN_URL", "REDIS_DRAFT_URL"):
        monkeypatch.delenv(var, raising=False)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)  # type: ignore[call-arg]

    message = str(exc_info.value)
    assert "DATABASE_URL" in message
    assert "REDIS_MAIN_URL" in message
    assert "REDIS_DRAFT_URL" in message
