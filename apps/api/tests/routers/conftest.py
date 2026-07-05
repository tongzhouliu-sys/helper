"""Shared fixtures for console router tests (DEVELOPMENT_PLAN.md
E4-T01): a real migrated Postgres seeded with one active owner member,
and a FastAPI TestClient wired the same way apps/api/tests/channel/
test_router.py's `client` fixture is (fakeredis Redis, mocked arq pool)
— these tests additionally need a real Postgres since they read/write
real rows, unlike the webhook router tests.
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

ALEMBIC_INI = Path(__file__).resolve().parents[4] / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


def _psycopg_dsn(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://")


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    try:
        with psycopg.connect(_psycopg_dsn(url), connect_timeout=2):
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
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    owner_wa_id = f"wa-owner-{owner_id}"

    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space (id, canonical_language, language_set) "
                "VALUES (:id, 'zh', ARRAY['zh', 'en'])"
            ),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'owner', 'zh', :wa_id, 'active')"
            ),
            {"id": owner_id, "space_id": space_id, "wa_id": owner_wa_id},
        )

    return {"space_id": space_id, "owner_id": owner_id, "owner_wa_id": owner_wa_id}


@pytest.fixture(autouse=True)
def _fake_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("api.app.Redis", fakeredis.FakeAsyncRedis)
    # A *real* arq/redis connection independent of the Redis class patched
    # above; without this, tests would silently enqueue real jobs against
    # whatever Redis happens to be reachable at REDIS_MAIN_URL.
    monkeypatch.setattr("api.app.create_pool", AsyncMock(return_value=AsyncMock()))


@pytest.fixture
def settings(database_url: str, valid_settings_env: dict[str, str]) -> Settings:
    env = dict(valid_settings_env)
    env["DATABASE_URL"] = database_url
    return Settings(_env_file=None, **env)  # type: ignore[call-arg]


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings=settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def owner_token(client: TestClient, seeded_owner: dict[str, object]) -> str:
    from api.auth.session import create_session

    # client.app.state.redis_main lives on the TestClient's own portal
    # event loop; awaiting it from pytest-asyncio's loop directly raises
    # "bound to a different event loop", so the call must go through the
    # portal too (same pattern apps/api/tests/channel/test_router.py uses
    # for every fakeredis interaction).
    token: str = client.portal.call(
        lambda: create_session(
            client.app.state.redis_main,  # type: ignore[attr-defined]
            member_id=seeded_owner["owner_id"],  # type: ignore[arg-type]
            space_id=seeded_owner["space_id"],  # type: ignore[arg-type]
        )
    )
    return token


@pytest.fixture
def auth_headers(owner_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {owner_token}"}
