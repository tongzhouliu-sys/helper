"""Fixtures for the Web-channel contract suite (E7-T12): a FastAPI TestClient
wired like apps/api/tests/routers/conftest.py (fakeredis + mocked arq pool)
over a real migrated Postgres. Kept local to tests/e2e so this suite is
self-contained. Skips when Postgres is unreachable.
"""

import os
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from unittest.mock import AsyncMock

import fakeredis
import psycopg
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from api.app import create_app
from api.settings import Settings
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"

_SETTINGS_ENV = {
    "REDIS_MAIN_URL": "redis://localhost:6379/0",
    "REDIS_DRAFT_URL": "redis://localhost:6380/0",
    "META_VERIFY_TOKEN": "t",
    "META_APP_SECRET": "t",
    "META_ACCESS_TOKEN": "t",
    "META_PHONE_NUMBER_ID": "t",
    "CONFIRMATION_TOKEN_SECRET": "test-confirmation-token-secret",
    "MEDIA_HMAC_SECRET": "test-media-hmac-secret",
}


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    try:
        with psycopg.connect(
            url.replace("postgresql+psycopg://", "postgresql://"), connect_timeout=2
        ):
            pass
    except psycopg.OperationalError as exc:
        pytest.skip(f"no reachable Postgres at {url}: {exc}")
    return url


@pytest_asyncio.fixture
async def migrated_engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = create_async_engine(database_url)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def seeded_owner(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id, owner_id = uuid.uuid4(), uuid.uuid4()
    owner_wa_id = f"wa-owner-{owner_id}"
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space (id, canonical_language, language_set) "
                "VALUES (:id, 'zh', ARRAY['zh','en'])"
            ),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'owner', 'zh', :wa, 'active')"
            ),
            {"id": owner_id, "space_id": space_id, "wa": owner_wa_id},
        )
    return {"space_id": space_id, "owner_id": owner_id, "owner_wa_id": owner_wa_id}


@pytest.fixture
def web_client(database_url: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr("api.app.Redis", fakeredis.FakeAsyncRedis)
    monkeypatch.setattr("api.app.create_pool", AsyncMock(return_value=AsyncMock()))
    settings = Settings(_env_file=None, DATABASE_URL=database_url, **_SETTINGS_ENV)  # type: ignore[arg-type]
    app = create_app(settings=settings)
    with TestClient(app) as client:
        yield client
