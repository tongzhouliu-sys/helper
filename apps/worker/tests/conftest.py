from collections.abc import AsyncIterator

import fakeredis
import pytest
import pytest_asyncio
from redis.asyncio import Redis


@pytest_asyncio.fixture
async def redis() -> AsyncIterator[Redis]:
    client = fakeredis.FakeAsyncRedis()
    yield client
    await client.aclose()


@pytest.fixture
def worker_settings_env() -> dict[str, str]:
    return {
        "DATABASE_URL": "postgresql+psycopg://u:p@localhost/db",
        "REDIS_MAIN_URL": "redis://localhost:6379/0",
        "REDIS_DRAFT_URL": "redis://localhost:6380/0",
        "META_ACCESS_TOKEN": "test-access-token",
        "META_PHONE_NUMBER_ID": "test-phone-number-id",
        "CONFIRMATION_TOKEN_SECRET": "test-confirmation-token-secret",
        "LITELLM_API_BASE": "http://localhost:4000",
        "LITELLM_MASTER_KEY": "sk-test-master-key",
    }
