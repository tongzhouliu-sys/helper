import pytest
from api.settings import Settings


@pytest.fixture
def valid_settings_env() -> dict[str, str]:
    """A complete, valid set of required settings values for tests that
    don't care about configuration itself (most of them) — only settings'
    own tests exercise missing/invalid values deliberately.
    """
    return {
        "DATABASE_URL": "postgresql+psycopg://u:p@localhost/db",
        "REDIS_MAIN_URL": "redis://localhost:6379/0",
        "REDIS_DRAFT_URL": "redis://localhost:6380/0",
        "META_VERIFY_TOKEN": "test-verify-token",
        "META_APP_SECRET": "test-app-secret",
        "META_ACCESS_TOKEN": "test-access-token",
        "META_PHONE_NUMBER_ID": "test-phone-number-id",
        "CONFIRMATION_TOKEN_SECRET": "test-confirmation-token-secret",
        "MEDIA_HMAC_SECRET": "test-media-hmac-secret",
    }


@pytest.fixture
def settings(valid_settings_env: dict[str, str]) -> Settings:
    return Settings(_env_file=None, **valid_settings_env)  # type: ignore[call-arg]
