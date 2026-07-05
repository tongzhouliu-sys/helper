"""U5 sedimentation proposal acceptance case (DEVELOPMENT_PLAN.md
E4-T05): a closed clarification -> T4 pushed to the owner -> accepting
publishes the entry through the same hook pipeline any publish gets, so
the helper ends up with an understanding-confirmation task. Also covers
"one at a time" queueing and the not-sedimentable no-op path.
"""

import json
import os
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock

import fakeredis
import psycopg
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from prompts import PromptLoader
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.channel.templates import load_template_registry
from worker.llm.client import ChatResult, EmbedResult
from worker.orchestrator.sediment import (
    SedimentProposalStore,
    accept_sediment_proposal,
    ignore_sediment_proposal,
    propose_sediment_from_closed_clarification,
)
from worker.tables import confirmation_task, consensus_state, fkb_entry

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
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
async def seeded(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    helper_id = uuid.uuid4()
    episode_id = uuid.uuid4()
    owner_wa_id = f"wa-owner-{owner_id}"
    helper_wa_id = f"wa-helper-{helper_id}"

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
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'helper', 'en', :wa_id, 'active')"
            ),
            {"id": helper_id, "space_id": space_id, "wa_id": helper_wa_id},
        )
        await conn.execute(
            text(
                "INSERT INTO employment_episode "
                "(id, space_id, helper_member_id, start_date, status) "
                "VALUES (:id, :space_id, :helper_id, '2026-01-01', 'active')"
            ),
            {"id": episode_id, "space_id": space_id, "helper_id": helper_id},
        )

    return {
        "space_id": space_id,
        "owner_id": owner_id,
        "helper_id": helper_id,
        "owner_wa_id": owner_wa_id,
        "helper_wa_id": helper_wa_id,
    }


async def _seed_closed_clarification(
    migrated_engine: AsyncEngine, seeded: dict[str, object], source_text: str
) -> uuid.UUID:
    event_id = uuid.uuid4()
    async with migrated_engine.begin() as conn:
        episode = (
            await conn.execute(
                text(
                    "SELECT id FROM employment_episode WHERE space_id = :space_id "
                    "AND status = 'active'"
                ),
                {"space_id": seeded["space_id"]},
            )
        ).one()
        await conn.execute(
            text(
                "INSERT INTO communication_event "
                "(id, space_id, episode_id, thread_id, event_type, initiator_id, state) "
                "VALUES (:id, :space_id, :episode_id, gen_random_uuid(), "
                "'clarification', :initiator_id, 'understood')"
            ),
            {
                "id": event_id,
                "space_id": seeded["space_id"],
                "episode_id": episode.id,
                "initiator_id": seeded["helper_id"],
            },
        )
        await conn.execute(
            text(
                "INSERT INTO event_content "
                "(id, event_id, space_id, source_lang, source_text, translations, media_refs, "
                "reused_frozen) "
                "VALUES (:id, :event_id, :space_id, 'en', :source_text, '{}'::jsonb, '{}', false)"
            ),
            {
                "id": uuid.uuid4(),
                "event_id": event_id,
                "space_id": seeded["space_id"],
                "source_text": source_text,
            },
        )
    return event_id


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def registry() -> dict:
    return load_template_registry()


@pytest.fixture
def proposal_store() -> SedimentProposalStore:
    return SedimentProposalStore(fakeredis.FakeAsyncRedis())


@pytest.fixture
def fake_wa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_message.return_value.id = "wamid.confirm-1"
    client.send_template.return_value.id = "wamid.t4-1"
    return client


def _sedimentable_judgment(canonical_text: str) -> str:
    return json.dumps(
        {
            "sedimentable": True,
            "layer": "l2_standard",
            "level": "hard_standard",
            "canonical_text": canonical_text,
            "reason": "recurring standard worth keeping",
        }
    )


async def test_propose_sends_t4_and_stores_the_proposal(
    migrated_engine: AsyncEngine,
    seeded: dict[str, object],
    prompt_loader: PromptLoader,
    registry: dict,
    proposal_store: SedimentProposalStore,
    fake_wa_client: AsyncMock,
) -> None:
    event_id = await _seed_closed_clarification(
        migrated_engine, seeded, "always use the north gate after 6pm"
    )
    fake_llm_client = AsyncMock()
    fake_llm_client.chat.return_value = ChatResult(
        text=_sedimentable_judgment("Always use the north gate after 6pm"),
        prompt_tokens=1,
        completion_tokens=1,
    )

    proposal_id = await propose_sediment_from_closed_clarification(
        migrated_engine,
        fake_llm_client,
        prompt_loader,
        fake_wa_client,
        proposal_store,
        registry,
        event_id=event_id,
        space_id=seeded["space_id"],  # type: ignore[arg-type]
    )

    assert proposal_id is not None
    fake_wa_client.send_template.assert_awaited_once()
    sent = fake_wa_client.send_template.call_args.kwargs
    assert sent["name"] == "sediment_proposal_zh"
    assert sent["to"] == seeded["owner_wa_id"]

    stored = await proposal_store.get(proposal_id)
    assert stored is not None
    assert stored["canonical_text"] == "Always use the north gate after 6pm"
    assert await proposal_store.get_current(seeded["owner_id"]) == proposal_id  # type: ignore[arg-type]


async def test_not_sedimentable_returns_none_and_sends_nothing(
    migrated_engine: AsyncEngine,
    seeded: dict[str, object],
    prompt_loader: PromptLoader,
    registry: dict,
    proposal_store: SedimentProposalStore,
    fake_wa_client: AsyncMock,
) -> None:
    event_id = await _seed_closed_clarification(
        migrated_engine, seeded, "I was a bit late today because of traffic"
    )
    fake_llm_client = AsyncMock()
    fake_llm_client.chat.return_value = ChatResult(
        text=json.dumps({"sedimentable": False}), prompt_tokens=1, completion_tokens=1
    )

    proposal_id = await propose_sediment_from_closed_clarification(
        migrated_engine,
        fake_llm_client,
        prompt_loader,
        fake_wa_client,
        proposal_store,
        registry,
        event_id=event_id,
        space_id=seeded["space_id"],  # type: ignore[arg-type]
    )

    assert proposal_id is None
    fake_wa_client.send_template.assert_not_called()


async def test_second_proposal_is_queued_while_one_is_pending(
    migrated_engine: AsyncEngine,
    seeded: dict[str, object],
    prompt_loader: PromptLoader,
    registry: dict,
    proposal_store: SedimentProposalStore,
    fake_wa_client: AsyncMock,
) -> None:
    first_event = await _seed_closed_clarification(migrated_engine, seeded, "first standard")
    second_event = await _seed_closed_clarification(migrated_engine, seeded, "second standard")

    fake_llm_client = AsyncMock()
    fake_llm_client.chat.side_effect = [
        ChatResult(
            text=_sedimentable_judgment("First standard"), prompt_tokens=1, completion_tokens=1
        ),
        ChatResult(
            text=_sedimentable_judgment("Second standard"), prompt_tokens=1, completion_tokens=1
        ),
    ]

    first_id = await propose_sediment_from_closed_clarification(
        migrated_engine,
        fake_llm_client,
        prompt_loader,
        fake_wa_client,
        proposal_store,
        registry,
        event_id=first_event,
        space_id=seeded["space_id"],  # type: ignore[arg-type]
    )
    second_id = await propose_sediment_from_closed_clarification(
        migrated_engine,
        fake_llm_client,
        prompt_loader,
        fake_wa_client,
        proposal_store,
        registry,
        event_id=second_event,
        space_id=seeded["space_id"],  # type: ignore[arg-type]
    )

    assert first_id is not None
    assert second_id is not None
    # only the first was actually sent — the second waits its turn.
    fake_wa_client.send_template.assert_awaited_once()
    assert await proposal_store.get_current(seeded["owner_id"]) == first_id  # type: ignore[arg-type]


async def test_accept_publishes_entry_dispatches_hooks_and_advances_queue(
    migrated_engine: AsyncEngine,
    seeded: dict[str, object],
    prompt_loader: PromptLoader,
    registry: dict,
    proposal_store: SedimentProposalStore,
    fake_wa_client: AsyncMock,
) -> None:
    event_id = await _seed_closed_clarification(
        migrated_engine, seeded, "always use the north gate after 6pm"
    )
    fake_llm_client = AsyncMock()
    fake_llm_client.chat.return_value = ChatResult(
        text=_sedimentable_judgment("Always use the north gate after 6pm"),
        prompt_tokens=1,
        completion_tokens=1,
    )

    proposal_id = await propose_sediment_from_closed_clarification(
        migrated_engine,
        fake_llm_client,
        prompt_loader,
        fake_wa_client,
        proposal_store,
        registry,
        event_id=event_id,
        space_id=seeded["space_id"],  # type: ignore[arg-type]
    )
    assert proposal_id is not None

    # the hooks' own translate_instant + embed calls, distinct from the
    # judgment call above.
    fake_llm_client.chat.return_value = ChatResult(
        text="始终在晚上6点后使用北门", prompt_tokens=1, completion_tokens=1
    )
    fake_llm_client.embed.return_value = EmbedResult(vector=[0.1] * 1024, prompt_tokens=1)

    entry_id = await accept_sediment_proposal(
        migrated_engine,
        fake_llm_client,
        prompt_loader,
        fake_wa_client,
        proposal_store,
        registry,
        proposal_id=proposal_id,
    )

    async with migrated_engine.connect() as conn:
        entry_row = (
            (await conn.execute(select(fkb_entry).where(fkb_entry.c.id == entry_id)))
            .mappings()
            .one()
        )
        consensus_row = (
            (
                await conn.execute(
                    select(consensus_state).where(consensus_state.c.entry_id == entry_id)
                )
            )
            .mappings()
            .one()
        )
        task_row = (
            (
                await conn.execute(
                    select(confirmation_task).where(confirmation_task.c.entry_id == entry_id)
                )
            )
            .mappings()
            .one()
        )

    assert entry_row["status"] == "published"
    assert entry_row["source"] == "communication_sediment"
    assert consensus_row["helper_member_id"] == seeded["helper_id"]
    assert consensus_row["state"] == "informed"
    assert task_row["member_id"] == seeded["helper_id"]

    assert await proposal_store.get(proposal_id) is None
    assert await proposal_store.get_current(seeded["owner_id"]) is None  # type: ignore[arg-type]


async def test_ignore_drops_proposal_and_advances_queue(
    migrated_engine: AsyncEngine,
    seeded: dict[str, object],
    prompt_loader: PromptLoader,
    registry: dict,
    proposal_store: SedimentProposalStore,
    fake_wa_client: AsyncMock,
) -> None:
    event_id = await _seed_closed_clarification(migrated_engine, seeded, "one-off remark")
    fake_llm_client = AsyncMock()
    fake_llm_client.chat.return_value = ChatResult(
        text=_sedimentable_judgment("some standard"), prompt_tokens=1, completion_tokens=1
    )

    proposal_id = await propose_sediment_from_closed_clarification(
        migrated_engine,
        fake_llm_client,
        prompt_loader,
        fake_wa_client,
        proposal_store,
        registry,
        event_id=event_id,
        space_id=seeded["space_id"],  # type: ignore[arg-type]
    )
    assert proposal_id is not None

    await ignore_sediment_proposal(
        migrated_engine, fake_wa_client, proposal_store, registry, proposal_id=proposal_id
    )

    assert await proposal_store.get(proposal_id) is None
    assert await proposal_store.get_current(seeded["owner_id"]) is None  # type: ignore[arg-type]

    async with migrated_engine.connect() as conn:
        count = (
            await conn.execute(
                text("SELECT count(*) FROM fkb_entry WHERE space_id = :space_id"),
                {"space_id": seeded["space_id"]},
            )
        ).scalar_one()
    assert count == 0
