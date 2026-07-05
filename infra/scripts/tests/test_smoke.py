"""Smoke-test helpers (DEVELOPMENT_PLAN.md E6-T06): the individual checks
pass against a healthy environment and fail clearly when infra is wrong.
Runs against the same Postgres/Redis the other DB tests use; skips if
unreachable.
"""

import os
import sys
from pathlib import Path
from typing import cast

import psycopg
import pytest
import redis

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "infra" / "scripts"))

import smoke  # noqa: E402

DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    try:
        with psycopg.connect(smoke._dsn(url), connect_timeout=2):
            pass
    except psycopg.OperationalError as exc:
        pytest.skip(f"no reachable Postgres at {url}: {exc}")
    return url


def _redis_url(env_var: str, default: str) -> str:
    url = os.environ.get(env_var, default)
    try:
        redis.Redis.from_url(url).ping()
    except redis.RedisError as exc:
        pytest.skip(f"no reachable Redis at {url}: {exc}")
    return url


def test_check_postgres_passes_on_migrated_db() -> None:
    from alembic import command
    from alembic.config import Config

    url = _database_url()
    config = Config(str(REPO_ROOT / "infra" / "alembic" / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    assert "migrated" in smoke.check_postgres(url)


def test_check_postgres_fails_when_unmigrated() -> None:
    # Point at a real server but a database with no schema: to_regclass -> None.
    url = _database_url()
    with pytest.raises((RuntimeError, psycopg.Error)):
        smoke.check_postgres(url.rsplit("/", 1)[0] + "/postgres")


def test_check_redis_reports_reachable() -> None:
    url = _redis_url("REDIS_MAIN_URL", "redis://localhost:6379/0")
    assert "reachable" in smoke.check_redis(url, "redis-main")


def test_draft_persistence_check() -> None:
    url = _redis_url("REDIS_DRAFT_URL", "redis://localhost:6380/0")
    client = redis.Redis.from_url(url)
    appendonly = cast("dict[str, str]", client.config_get("appendonly")).get("appendonly")
    save = cast("dict[str, str]", client.config_get("save")).get("save")
    if appendonly == "no" and save in ("", None):
        assert "disabled" in smoke.check_draft_redis_no_persistence(url)
    else:
        with pytest.raises(RuntimeError):
            smoke.check_draft_redis_no_persistence(url)
