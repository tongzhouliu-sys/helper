"""Monthly summary export + delivery (DEVELOPMENT_PLAN.md E5-T02): a
confirmed summary is rendered, stored (export_ref written back), and
delivered to BOTH parties as a T3 notice + document message. PDF
rendering is stubbed (WeasyPrint's native libs aren't in CI), same
posture as the LLM being mocked elsewhere.
"""

import os
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock

import psycopg
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.channel.templates import load_template_registry
from worker.export import summary_export
from worker.export.storage import LocalStorage
from worker.tables import summary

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
async def seeded_summary(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id, owner_id, helper_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    episode_id, summary_id = uuid.uuid4(), uuid.uuid4()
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
                "INSERT INTO summary (id, space_id, episode_id, period_type, range_start, "
                "range_end, sections, status) VALUES (:id, :space_id, :episode_id, 'monthly', "
                "'2026-06-01', '2026-06-30', :sections, 'confirmed')"
            ),
            {
                "id": summary_id,
                "space_id": space_id,
                "episode_id": episode_id,
                "sections": '{"improved":"a","recognition":"b","in_progress":"c","attention":"d"}',
            },
        )
    return {"summary_id": summary_id, "space_id": space_id}


@pytest.fixture
def fake_wa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_template.return_value.id = "wamid.t3"
    client.send_document.return_value.id = "wamid.doc"
    return client


async def test_export_stores_ref_and_delivers_to_both_parties(
    migrated_engine: AsyncEngine,
    seeded_summary: dict,
    fake_wa_client: AsyncMock,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Stub the native PDF render; this test is about orchestration, not glyphs.
    monkeypatch.setattr(summary_export, "render_summary_pdf", lambda _html: b"%PDF-1.4 stub")

    ref = await summary_export.export_monthly_summary(
        migrated_engine,
        LocalStorage(tmp_path),
        fake_wa_client,
        load_template_registry(),
        summary_id=seeded_summary["summary_id"],
    )

    # Stored, and export_ref written back to the summary row.
    assert Path(ref).read_bytes() == b"%PDF-1.4 stub"
    async with migrated_engine.connect() as conn:
        row = (
            (
                await conn.execute(
                    select(summary).where(summary.c.id == seeded_summary["summary_id"])
                )
            )
            .mappings()
            .one()
        )
    assert row["export_ref"] == ref

    # Both active parties get the T3 notice and the PDF document.
    assert fake_wa_client.send_template.await_count == 2
    assert fake_wa_client.send_document.await_count == 2


async def test_export_missing_summary_raises(
    migrated_engine: AsyncEngine, fake_wa_client: AsyncMock, tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match="no summary"):
        await summary_export.export_monthly_summary(
            migrated_engine,
            LocalStorage(tmp_path),
            fake_wa_client,
            load_template_registry(),
            summary_id=uuid.uuid4(),
        )
