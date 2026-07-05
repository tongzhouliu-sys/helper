"""Fixtures for migration tests.

These tests need a real, reachable Postgres (with pgvector installed) to
run against — DATABASE_URL, same variable the app and CI use (see
.env.example, .github/workflows/ci.yml). When no such database is
reachable (e.g. a contributor hasn't run `make up` yet) the whole suite
skips instead of failing, since this is an environment gap, not a code
defect.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"

DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


def _psycopg_dsn(sqlalchemy_url: str) -> str:
    """psycopg (v3) doesn't understand SQLAlchemy's "+driver" URL qualifier."""
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://")


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    try:
        with psycopg.connect(_psycopg_dsn(url), connect_timeout=2):
            pass
    except psycopg.OperationalError as exc:
        pytest.skip(f"no reachable Postgres at {url}: {exc}")
    return url


@pytest.fixture
def alembic_config(db_url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", db_url)
    return config


@pytest.fixture
def db_connection(db_url: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(_psycopg_dsn(db_url), autocommit=True) as conn:
        yield conn


@pytest.fixture
def migrated_db(alembic_config: Config, db_url: str) -> Iterator[str]:
    """Upgrade to head for the test, downgrade to base on teardown."""
    command.upgrade(alembic_config, "head")
    try:
        yield db_url
    finally:
        command.downgrade(alembic_config, "base")
