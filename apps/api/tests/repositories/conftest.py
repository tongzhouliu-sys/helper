"""Repository-layer integration tests run against a real, migrated
Postgres provisioned by testcontainers (tech plan §10.1). This needs a
reachable Docker daemon; when none is available the whole directory
skips rather than failing, since that's an environment gap, not a
code defect.
"""

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from testcontainers.postgres import PostgresContainer

ALEMBIC_INI = Path(__file__).resolve().parents[4] / "infra" / "alembic" / "alembic.ini"


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    try:
        container = PostgresContainer("pgvector/pgvector:pg16", driver="psycopg")
        container.start()
    except Exception as exc:  # noqa: BLE001 - testcontainers raises assorted docker errors
        pytest.skip(f"no Docker available for testcontainers: {exc}")
        return

    try:
        yield container.get_connection_url()
    finally:
        container.stop()


@pytest_asyncio.fixture(scope="session")
async def migrated_engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")

    engine = create_async_engine(database_url)
    try:
        yield engine
    finally:
        await engine.dispose()
