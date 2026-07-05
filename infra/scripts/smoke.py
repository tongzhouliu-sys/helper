"""Deployment smoke test (§9, DEVELOPMENT_PLAN.md E6-T06): verifies a
freshly-deployed environment's infrastructure is wired correctly —
Postgres reachable + migrated, both Redis instances reachable, the draft
Redis has persistence disabled (P5/G4), and (if API_BASE_URL is set) the
api /health endpoint answers 200. Exit 0 on success, non-zero with a
report on the first failure.

    python -m infra.scripts.smoke        # uses DATABASE_URL / REDIS_*_URL / API_BASE_URL
"""

import os
import sys
import urllib.request
from typing import cast
from urllib.error import URLError

import psycopg
import redis


def _dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


def check_postgres(database_url: str) -> str:
    with psycopg.connect(_dsn(database_url), connect_timeout=5) as conn:
        row = conn.execute("SELECT to_regclass('public.household_space')").fetchone()
    if row is None or row[0] is None:
        raise RuntimeError("household_space table missing — migrations not applied")
    return "postgres reachable and migrated"


def check_redis(url: str, label: str) -> str:
    client = redis.Redis.from_url(url)
    if not client.ping():
        raise RuntimeError(f"{label} ping failed")
    return f"{label} reachable"


def check_draft_redis_no_persistence(url: str) -> str:
    client = redis.Redis.from_url(url)
    appendonly = cast("dict[str, str]", client.config_get("appendonly")).get("appendonly")
    save = cast("dict[str, str]", client.config_get("save")).get("save")
    if appendonly != "no" or save not in ("", None):
        raise RuntimeError(
            f"draft redis must have persistence off (P5/G4): appendonly={appendonly} save={save!r}"
        )
    return "draft redis persistence disabled (P5/G4)"


def check_api_health(base_url: str) -> str:
    with urllib.request.urlopen(f"{base_url}/health", timeout=5) as resp:  # noqa: S310
        if resp.status != 200:
            raise RuntimeError(f"/health returned {resp.status}")
    return "api /health 200"


def run() -> list[str]:
    results: list[str] = []
    results.append(check_postgres(os.environ["DATABASE_URL"]))
    results.append(check_redis(os.environ["REDIS_MAIN_URL"], "redis-main"))
    results.append(check_redis(os.environ["REDIS_DRAFT_URL"], "redis-draft"))
    results.append(check_draft_redis_no_persistence(os.environ["REDIS_DRAFT_URL"]))
    api_base = os.environ.get("API_BASE_URL")
    if api_base:
        try:
            results.append(check_api_health(api_base))
        except URLError as exc:
            raise RuntimeError(f"api /health unreachable at {api_base}: {exc}") from exc
    return results


def main() -> int:
    try:
        for line in run():
            print(f"  ok: {line}")
    except (RuntimeError, KeyError, psycopg.OperationalError, redis.RedisError) as exc:
        print(f"SMOKE FAILED: {exc}", file=sys.stderr)
        return 1
    print("smoke test passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
