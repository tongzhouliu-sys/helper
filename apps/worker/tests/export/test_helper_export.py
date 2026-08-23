"""Employee export pack (DEVELOPMENT_PLAN.md E5-T05, §3.4-G4): the pack
contains the helper's episodes, their communication events + summaries,
and the helper's consensus rows — sample-compared against seeded rows.
"""

import json
import os
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import fakeredis
import psycopg
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.export.helper_export import (
    build_helper_export_data,
    export_helper_records,
    export_state_key,
    run_helper_export,
)
from worker.export.storage import LocalStorage

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


def _psycopg_dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://")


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
async def seeded(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id, owner_id, helper_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    episode_id, entry_id = uuid.uuid4(), uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO household_space (id, canonical_language, language_set) "
                "VALUES (:id, 'zh', ARRAY['zh','en'])"
            ),
            {"id": space_id},
        )
        for mid, role, lang in ((owner_id, "owner", "zh"), (helper_id, "helper", "en")):
            await conn.execute(
                text(
                    "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                    "VALUES (:id, :space_id, :role, :lang, :wa_id, 'active')"
                ),
                {"id": mid, "space_id": space_id, "role": role, "lang": lang, "wa_id": f"wa-{mid}"},
            )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper_id, '2026-06-01', 'active')"
            ),
            {"id": episode_id, "space_id": space_id, "helper_id": helper_id},
        )
        await conn.execute(
            text(
                "INSERT INTO communication_event (id, space_id, episode_id, thread_id, "
                "event_type, initiator_id, visibility, related_entries, state, delivered_at) "
                "VALUES (gen_random_uuid(), :space_id, :episode_id, gen_random_uuid(), "
                "'issue_request', :owner_id, 'both', '{}', 'delivered', now())"
            ),
            {"space_id": space_id, "episode_id": episode_id, "owner_id": owner_id},
        )
        await conn.execute(
            text(
                "INSERT INTO fkb_entry (id, space_id, layer, level, canonical_text, reason, "
                "source, version, status) VALUES (:id, :space_id, 'l2_standard', 'hard_standard', "
                "'x', 'y', 'manual_entry', 1, 'published')"
            ),
            {"id": entry_id, "space_id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO consensus_state (id, space_id, entry_id, helper_member_id, "
                "episode_id, state) VALUES (gen_random_uuid(), :space_id, :entry_id, :helper_id, "
                ":episode_id, 'understood')"
            ),
            {
                "space_id": space_id,
                "entry_id": entry_id,
                "helper_id": helper_id,
                "episode_id": episode_id,
            },
        )
        await conn.execute(
            text(
                "INSERT INTO summary (id, space_id, episode_id, period_type, range_start, "
                "range_end, sections, status) VALUES (gen_random_uuid(), :space_id, :episode_id, "
                "'monthly', '2026-06-01', '2026-06-30', '{}'::jsonb, 'confirmed')"
            ),
            {"space_id": space_id, "episode_id": episode_id},
        )
    return {"space_id": space_id, "helper_id": helper_id, "episode_id": episode_id}


async def test_export_data_covers_helper_records(
    migrated_engine: AsyncEngine, seeded: dict
) -> None:
    data = await build_helper_export_data(
        migrated_engine, space_id=seeded["space_id"], helper_member_id=seeded["helper_id"]
    )
    assert len(data["episodes"]) == 1
    assert len(data["communication_events"]) == 1
    assert len(data["consensus_state"]) == 1
    assert len(data["summaries"]) == 1
    assert data["episodes"][0]["id"] == str(seeded["episode_id"])
    assert data["consensus_state"][0]["state"] == "understood"


async def test_export_helper_records_stores_json_and_pdf(
    migrated_engine: AsyncEngine,
    seeded: dict,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import worker.export.helper_export as mod

    monkeypatch.setattr(mod, "render_pdf", lambda _html: b"%PDF-1.4 stub")
    refs = await export_helper_records(
        migrated_engine,
        LocalStorage(tmp_path),
        space_id=seeded["space_id"],
        helper_member_id=seeded["helper_id"],
    )
    # JSON pack round-trips and matches the DB sample.
    payload = json.loads(Path(refs["json_ref"]).read_text(encoding="utf-8"))
    assert payload["helper_member_id"] == str(seeded["helper_id"])
    assert len(payload["communication_events"]) == 1
    assert Path(refs["pdf_ref"]).read_bytes() == b"%PDF-1.4 stub"


async def test_run_helper_export_records_state_in_redis(
    migrated_engine: AsyncEngine,
    seeded: dict,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """E10-T10: the job records the pack refs in Redis so the API's
    /me/export can report status and serve the download."""
    import worker.export.helper_export as mod

    monkeypatch.setattr(mod, "render_pdf", lambda _html: b"%PDF-1.4 stub")
    redis = fakeredis.FakeAsyncRedis()
    ctx: dict = {
        "db_engine": migrated_engine,
        "storage": LocalStorage(tmp_path),
        "redis": redis,
    }
    await run_helper_export(
        ctx,
        space_id=str(seeded["space_id"]),
        helper_member_id=str(seeded["helper_id"]),
    )
    raw = await redis.get(export_state_key(str(seeded["helper_id"])))
    assert raw is not None
    state = json.loads(raw)
    assert state["json_ref"].endswith(".json")
    assert state["pdf_ref"].endswith(".pdf")
    assert "exported_at" in state
    assert Path(state["json_ref"]).is_file()


async def test_archived_episode_rejects_related_write(
    migrated_engine: AsyncEngine, seeded: dict
) -> None:
    # G4: once archived, related writes are refused by the DB trigger.
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("UPDATE employment_episode SET status='archived' WHERE id=:id"),
            {"id": seeded["episode_id"]},
        )
    with pytest.raises(Exception):  # noqa: B017, PT011 — trigger RAISE EXCEPTION
        async with migrated_engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO communication_event (id, space_id, episode_id, thread_id, "
                    "event_type, initiator_id, visibility, related_entries, state, delivered_at) "
                    "VALUES (gen_random_uuid(), :space_id, :episode_id, gen_random_uuid(), "
                    "'issue_request', :helper_id, 'both', '{}', 'delivered', now())"
                ),
                {
                    "space_id": seeded["space_id"],
                    "episode_id": seeded["episode_id"],
                    "helper_id": seeded["helper_id"],
                },
            )
