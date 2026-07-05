"""U1 context assembly integration (DEVELOPMENT_PLAN.md E2-T04): thread
history + retrieval + language config combined, and rendered into the
space-context layer PromptLoader expects. Needs a real, migrated
Postgres; skips if unreachable.
"""

import os
import sys
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock

import psycopg
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from prompts import PromptLoader
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.llm.client import ChatResult
from worker.orchestrator.context import assemble_context, fetch_thread_history, render_space_context

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
SEED_SCRIPTS_DIR = REPO_ROOT / "infra" / "scripts"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"

sys.path.insert(0, str(SEED_SCRIPTS_DIR))
from seed import parse_args, seed  # noqa: E402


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
async def seeded_space(migrated_engine: AsyncEngine, database_url: str) -> dict[str, uuid.UUID]:
    args = parse_args(
        [
            "--owner-wa-id",
            f"owner-{uuid.uuid4()}",
            "--helper-wa-id",
            f"helper-{uuid.uuid4()}",
            "--database-url",
            database_url,
        ]
    )
    return await seed(args)


async def test_fetch_thread_history_returns_events_newest_first(
    migrated_engine: AsyncEngine, seeded_space: dict[str, uuid.UUID]
) -> None:
    thread_id = uuid.uuid4()
    async with migrated_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO communication_event "
                "(id, space_id, episode_id, thread_id, event_type, initiator_id, delivered_at) "
                "VALUES (gen_random_uuid(), :space_id, :episode_id, :thread_id, "
                "'issue_request', :owner_id, now() - interval '2 hours')"
            ),
            {
                "space_id": seeded_space["space_id"],
                "episode_id": seeded_space["episode_id"],
                "thread_id": thread_id,
                "owner_id": seeded_space["owner_id"],
            },
        )
        await conn.execute(
            text(
                "INSERT INTO communication_event "
                "(id, space_id, episode_id, thread_id, event_type, initiator_id, delivered_at) "
                "VALUES (gen_random_uuid(), :space_id, :episode_id, :thread_id, "
                "'clarification', :owner_id, now())"
            ),
            {
                "space_id": seeded_space["space_id"],
                "episode_id": seeded_space["episode_id"],
                "thread_id": thread_id,
                "owner_id": seeded_space["owner_id"],
            },
        )

    history = await fetch_thread_history(migrated_engine, seeded_space["space_id"], thread_id)

    assert len(history) == 2
    assert history[0].event_type == "clarification"
    assert history[1].event_type == "issue_request"


async def test_fetch_thread_history_empty_for_new_thread(
    migrated_engine: AsyncEngine, seeded_space: dict[str, uuid.UUID]
) -> None:
    history = await fetch_thread_history(migrated_engine, seeded_space["space_id"], uuid.uuid4())
    assert history == []


async def test_assemble_context_combines_intent_retrieval_and_history(
    migrated_engine: AsyncEngine, seeded_space: dict[str, uuid.UUID]
) -> None:
    fake_llm = AsyncMock()
    fake_llm.chat.return_value = ChatResult(text="厨房", prompt_tokens=1, completion_tokens=1)

    context = await assemble_context(
        migrated_engine,
        fake_llm,
        PromptLoader(),
        space_id=seeded_space["space_id"],
        thread_id=uuid.uuid4(),
        speaker_role="owner",
        source_lang="zh",
        source_text="厨房",
        canonical_language="zh",
        target_language="en",
    )

    assert context.normalized_intent.canonical_text == "厨房"
    assert seeded_space["fkb_entry_id"] in {e.entry_id for e in context.retrieved_entries}
    assert context.thread_history == []
    assert context.canonical_language == "zh"
    assert context.target_language == "en"


async def test_assemble_context_skips_retrieval_when_ambiguous(
    migrated_engine: AsyncEngine, seeded_space: dict[str, uuid.UUID]
) -> None:
    fake_llm = AsyncMock()
    fake_llm.chat.return_value = ChatResult(
        text="AMBIGUOUS: which item?", prompt_tokens=1, completion_tokens=1
    )

    context = await assemble_context(
        migrated_engine,
        fake_llm,
        PromptLoader(),
        space_id=seeded_space["space_id"],
        thread_id=uuid.uuid4(),
        speaker_role="owner",
        source_lang="zh",
        source_text="这个",
        canonical_language="zh",
        target_language="en",
    )

    assert context.normalized_intent.is_ambiguous is True
    assert context.retrieved_entries == []


def test_render_space_context_includes_all_sections() -> None:
    from worker.orchestrator.context import AssembledContext, ThreadEvent
    from worker.orchestrator.intent import NormalizedIntent
    from worker.orchestrator.retrieval import RetrievedEntry

    entry_id = uuid.uuid4()
    context = AssembledContext(
        normalized_intent=NormalizedIntent(is_ambiguous=False, canonical_text="厨房"),
        retrieved_entries=[
            RetrievedEntry(
                entry_id=entry_id,
                canonical_text="厨房台面每日擦拭一次",
                level="hard_standard",
                layer="l2_standard",
                source="document_import",
            )
        ],
        thread_history=[
            ThreadEvent(event_type="issue_request", delivered_at="2026-01-01T00:00:00")
        ],
        canonical_language="zh",
        target_language="en",
    )

    rendered = render_space_context(context)
    assert "zh" in rendered
    assert "en" in rendered
    assert str(entry_id) in rendered
    assert "issue_request" in rendered
