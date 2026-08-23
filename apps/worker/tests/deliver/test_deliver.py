"""deliver() acceptance case (DEVELOPMENT_PLAN.md E2-T08): the G6-item-1
send gate ("no valid token, no send") and the success-path transaction
that keeps communication_event + event_content + message_delivery
consistent, against a real migrated Postgres. Skips DB-backed cases if no
database is reachable (same pattern as tests/test_delivery.py).

Draft-store payloads here are built by hand to match the contract
deliver() documents (space_id/thread_id alongside draft), rather than via
worker.orchestrator.delivery.modify_draft() — that call site doesn't
carry those two keys yet, which is a known gap left for E2-T09's full
pipeline wiring, out of this task's apps/worker/deliver//apps/worker/
translate/ scope.
"""

import json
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
from prompts import PromptLoader
from schemas.tokens import ConfirmationToken
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.channel.web import WebPort
from worker.deliver.deliver import (
    DraftNotFoundError,
    G3ViolationError,
    MissingOrInvalidTokenError,
    NoActiveRecipientError,
    deliver,
)
from worker.llm.client import ChatResult
from worker.outbound import OutboundClient
from worker.state.drafts import DraftStore

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"
TOKEN_SECRET = "test-token-secret"
TRANSLATED_TEXT = "The kitchen counter still has oil residue"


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


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_llm_client() -> AsyncMock:
    client = AsyncMock()
    client.chat.return_value = ChatResult(
        text=TRANSLATED_TEXT, prompt_tokens=1, completion_tokens=1
    )
    return client


@pytest.fixture
def fake_pywa_client() -> AsyncMock:
    client = AsyncMock()
    client.send_message.return_value.id = "wamid.stub-1"
    return client


@pytest.fixture
def outbound(fake_pywa_client: AsyncMock) -> OutboundClient:
    return OutboundClient(fake_pywa_client)


@pytest.fixture
def draft_store(redis) -> DraftStore:  # noqa: ANN001 - fixture from conftest
    return DraftStore(redis)


def _draft_payload(*, space_id: uuid.UUID, thread_id: uuid.UUID) -> dict:
    return {
        "space_id": str(space_id),
        "thread_id": str(thread_id),
        "draft": {
            "event_type": "issue_request",
            "source_lang": "zh",
            "target_lang": "en",
            "source_text": "厨房台面还有油渍",
            "referenced_entries": [],
            "level": "hard_standard",
        },
    }


# --- send gate: no valid token, no send ------------------------------------


async def test_deliver_rejects_missing_token(
    draft_store: DraftStore,
    fake_llm_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    fake_pywa_client: AsyncMock,
) -> None:
    with pytest.raises(MissingOrInvalidTokenError):
        await deliver(
            draft_id="draft-1",
            member_id=str(uuid.uuid4()),
            confirmation_token="",
            token_secret=TOKEN_SECRET,
            engine=None,  # type: ignore[arg-type]  # never reached
            draft_store=draft_store,
            llm_client=fake_llm_client,
            prompt_loader=prompt_loader,
            outbound=outbound,
        )
    fake_llm_client.chat.assert_not_called()
    fake_pywa_client.send_message.assert_not_called()


async def test_deliver_rejects_tampered_token(
    draft_store: DraftStore,
    fake_llm_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    fake_pywa_client: AsyncMock,
) -> None:
    member_id = str(uuid.uuid4())
    token = ConfirmationToken("a-different-secret").issue("draft-1", member_id, 300)

    with pytest.raises(MissingOrInvalidTokenError):
        await deliver(
            draft_id="draft-1",
            member_id=member_id,
            confirmation_token=token,
            token_secret=TOKEN_SECRET,
            engine=None,  # type: ignore[arg-type]
            draft_store=draft_store,
            llm_client=fake_llm_client,
            prompt_loader=prompt_loader,
            outbound=outbound,
        )
    fake_llm_client.chat.assert_not_called()
    fake_pywa_client.send_message.assert_not_called()


async def test_deliver_rejects_expired_token(
    draft_store: DraftStore,
    fake_llm_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    fake_pywa_client: AsyncMock,
) -> None:
    member_id = str(uuid.uuid4())
    # Issued long ago (1970) with a 60s window: expired relative to real now().
    token = ConfirmationToken(TOKEN_SECRET).issue("draft-1", member_id, 60, now=1_000_000)

    with pytest.raises(MissingOrInvalidTokenError):
        await deliver(
            draft_id="draft-1",
            member_id=member_id,
            confirmation_token=token,
            token_secret=TOKEN_SECRET,
            engine=None,  # type: ignore[arg-type]
            draft_store=draft_store,
            llm_client=fake_llm_client,
            prompt_loader=prompt_loader,
            outbound=outbound,
        )
    fake_llm_client.chat.assert_not_called()
    fake_pywa_client.send_message.assert_not_called()


async def test_deliver_raises_when_draft_not_found(
    draft_store: DraftStore,
    fake_llm_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
) -> None:
    member_id = str(uuid.uuid4())
    token = ConfirmationToken(TOKEN_SECRET).issue("draft-1", member_id, 300)

    with pytest.raises(DraftNotFoundError):
        await deliver(
            draft_id="draft-1",
            member_id=member_id,
            confirmation_token=token,
            token_secret=TOKEN_SECRET,
            engine=None,  # type: ignore[arg-type]
            draft_store=draft_store,
            llm_client=fake_llm_client,
            prompt_loader=prompt_loader,
            outbound=outbound,
        )


# --- DB-backed cases --------------------------------------------------------


async def test_deliver_raises_when_no_active_counterpart(
    migrated_engine: AsyncEngine,
    draft_store: DraftStore,
    fake_llm_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
) -> None:
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    thread_id = uuid.uuid4()

    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'owner', 'zh', :wa_id, 'active')"
            ),
            {"id": owner_id, "space_id": space_id, "wa_id": f"wa-owner-{owner_id}"},
        )
        # No helper member, no employment_episode: nothing to deliver to.

    member_id = str(owner_id)
    draft_id = "draft-1"
    await draft_store.save(
        member_id, draft_id, _draft_payload(space_id=space_id, thread_id=thread_id)
    )
    token = ConfirmationToken(TOKEN_SECRET).issue(draft_id, member_id, 300)

    with pytest.raises(NoActiveRecipientError):
        await deliver(
            draft_id=draft_id,
            member_id=member_id,
            confirmation_token=token,
            token_secret=TOKEN_SECRET,
            engine=migrated_engine,
            draft_store=draft_store,
            llm_client=fake_llm_client,
            prompt_loader=prompt_loader,
            outbound=outbound,
        )


@pytest_asyncio.fixture
async def seeded_space(migrated_engine: AsyncEngine) -> dict[str, object]:
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    helper_id = uuid.uuid4()
    episode_id = uuid.uuid4()
    helper_wa_id = f"wa-helper-{helper_id}"

    async with migrated_engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'owner', 'zh', :wa_id, 'active')"
            ),
            {"id": owner_id, "space_id": space_id, "wa_id": f"wa-owner-{owner_id}"},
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
        "episode_id": episode_id,
        "helper_wa_id": helper_wa_id,
    }


async def test_deliver_success_path_writes_consistent_rows_in_target_language(
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    draft_store: DraftStore,
    fake_llm_client: AsyncMock,
    fake_pywa_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
) -> None:
    space_id = seeded_space["space_id"]
    owner_id = seeded_space["owner_id"]
    thread_id = uuid.uuid4()
    member_id = str(owner_id)
    draft_id = "draft-1"

    await draft_store.save(
        member_id, draft_id, _draft_payload(space_id=space_id, thread_id=thread_id)
    )
    token = ConfirmationToken(TOKEN_SECRET).issue(draft_id, member_id, 300)

    result = await deliver(
        draft_id=draft_id,
        member_id=member_id,
        confirmation_token=token,
        token_secret=TOKEN_SECRET,
        engine=migrated_engine,
        draft_store=draft_store,
        llm_client=fake_llm_client,
        prompt_loader=prompt_loader,
        outbound=outbound,
    )

    assert result.target_text == TRANSLATED_TEXT
    sent_kwargs = fake_pywa_client.send_message.call_args.kwargs
    assert sent_kwargs["to"] == seeded_space["helper_wa_id"]
    assert sent_kwargs["text"] == TRANSLATED_TEXT

    async with migrated_engine.connect() as conn:
        event_row = (
            (
                await conn.execute(
                    text(
                        "SELECT space_id, episode_id, thread_id, event_type, initiator_id, state "
                        "FROM communication_event WHERE id = :id"
                    ),
                    {"id": result.event_id},
                )
            )
            .mappings()
            .one()
        )
        content_row = (
            (
                await conn.execute(
                    text(
                        "SELECT source_lang, source_text, translations, reused_frozen "
                        "FROM event_content WHERE event_id = :id"
                    ),
                    {"id": result.event_id},
                )
            )
            .mappings()
            .one()
        )
        delivery_row = (
            (
                await conn.execute(
                    text(
                        "SELECT event_id, status, wa_message_id "
                        "FROM message_delivery WHERE id = :id"
                    ),
                    {"id": result.delivery_id},
                )
            )
            .mappings()
            .one()
        )

    assert event_row["space_id"] == space_id
    assert event_row["episode_id"] == seeded_space["episode_id"]
    assert event_row["thread_id"] == thread_id
    assert event_row["initiator_id"] == owner_id
    assert event_row["state"] == "delivered"

    assert content_row["source_lang"] == "zh"
    assert content_row["source_text"] == "厨房台面还有油渍"
    assert content_row["translations"] == {"en": TRANSLATED_TEXT}
    assert content_row["reused_frozen"] is False

    assert delivery_row["event_id"] == result.event_id
    assert delivery_row["status"] == "sent"
    assert delivery_row["wa_message_id"] == "wamid.stub-1"

    assert await draft_store.get(member_id, draft_id) is None


# --- E7-T06 delivery routing (V1.1 §2.2) -----------------------------------


async def _set_channel(
    engine: AsyncEngine, member_id: object, channel: str, preference: str
) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO member_channel (id, member_id, channel, preference) "
                "VALUES (gen_random_uuid(), :member_id, :channel, :preference)"
            ),
            {"member_id": member_id, "channel": channel, "preference": preference},
        )


async def test_web_primary_recipient_publishes_realtime_and_skips_whatsapp(
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    draft_store: DraftStore,
    fake_llm_client: AsyncMock,
    fake_pywa_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    redis: object,
) -> None:
    await _set_channel(migrated_engine, seeded_space["helper_id"], "web", "primary")
    await _set_channel(migrated_engine, seeded_space["helper_id"], "whatsapp", "secondary")

    member_id = str(seeded_space["owner_id"])
    draft_id = "draft-web"
    thread_id = uuid.uuid4()
    await draft_store.save(
        member_id, draft_id, _draft_payload(space_id=seeded_space["space_id"], thread_id=thread_id)
    )
    token = ConfirmationToken(TOKEN_SECRET).issue(draft_id, member_id, 300)

    result = await deliver(
        draft_id=draft_id,
        member_id=member_id,
        confirmation_token=token,
        token_secret=TOKEN_SECRET,
        engine=migrated_engine,
        draft_store=draft_store,
        llm_client=fake_llm_client,
        prompt_loader=prompt_loader,
        outbound=outbound,
        web_port=WebPort(redis),  # type: ignore[arg-type]
    )

    # web-primary: WhatsApp is NOT sent now (deferred to escalation).
    fake_pywa_client.send_message.assert_not_called()
    assert result.escalation_pending is True

    async with migrated_engine.connect() as conn:
        delivery = (
            (
                await conn.execute(
                    text("SELECT channel, status FROM message_delivery WHERE event_id = :id"),
                    {"id": result.event_id},
                )
            )
            .mappings()
            .all()
        )
    channels = {row["channel"] for row in delivery}
    assert channels == {"web"}

    # event.delivered was published to the helper's realtime channel.
    buffered = await redis.zrangebyscore(f"rt:recent:{seeded_space['helper_id']}", "-inf", "+inf")
    assert len(buffered) == 1
    payload = json.loads(buffered[0])
    assert payload["type"] == "event.delivered"
    assert payload["ref_id"] == str(result.event_id)


async def test_whatsapp_primary_recipient_preserves_v1_behavior(
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    draft_store: DraftStore,
    fake_llm_client: AsyncMock,
    fake_pywa_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
    redis: object,
) -> None:
    await _set_channel(migrated_engine, seeded_space["helper_id"], "whatsapp", "primary")
    await _set_channel(migrated_engine, seeded_space["helper_id"], "web", "off")

    member_id = str(seeded_space["owner_id"])
    draft_id = "draft-wa"
    thread_id = uuid.uuid4()
    await draft_store.save(
        member_id, draft_id, _draft_payload(space_id=seeded_space["space_id"], thread_id=thread_id)
    )
    token = ConfirmationToken(TOKEN_SECRET).issue(draft_id, member_id, 300)

    result = await deliver(
        draft_id=draft_id,
        member_id=member_id,
        confirmation_token=token,
        token_secret=TOKEN_SECRET,
        engine=migrated_engine,
        draft_store=draft_store,
        llm_client=fake_llm_client,
        prompt_loader=prompt_loader,
        outbound=outbound,
        web_port=WebPort(redis),  # type: ignore[arg-type]
    )

    # whatsapp-primary: identical to V1.0 — WhatsApp sent, one whatsapp row.
    sent = fake_pywa_client.send_message.call_args.kwargs
    assert sent["to"] == seeded_space["helper_wa_id"]
    assert sent["text"] == TRANSLATED_TEXT
    assert result.escalation_pending is False

    async with migrated_engine.connect() as conn:
        delivery = (
            (
                await conn.execute(
                    text("SELECT channel FROM message_delivery WHERE event_id = :id"),
                    {"id": result.event_id},
                )
            )
            .mappings()
            .all()
        )
    assert {row["channel"] for row in delivery} == {"whatsapp"}
    # web is off → nothing published to realtime.
    assert await redis.zcard(f"rt:recent:{seeded_space['helper_id']}") == 0


async def test_deliver_redline_stores_back_translation(
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    draft_store: DraftStore,
    fake_pywa_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
) -> None:
    """Safety-redline content stores a back_translation under the reserved
    translations key (01 §U3, 02 §5.7, V1.1 §6.3), so the receiver's inbox
    and the sender's timeline can surface the redline marker."""
    back_translated = "厨房台面还有油渍（回译）"
    llm_client = AsyncMock()
    llm_client.chat.side_effect = [
        ChatResult(text=TRANSLATED_TEXT, prompt_tokens=1, completion_tokens=1),
        ChatResult(text=back_translated, prompt_tokens=1, completion_tokens=1),
    ]

    space_id = seeded_space["space_id"]
    owner_id = seeded_space["owner_id"]
    thread_id = uuid.uuid4()
    member_id = str(owner_id)
    draft_id = "draft-redline"
    payload = _draft_payload(space_id=space_id, thread_id=thread_id)
    payload["draft"]["level"] = "safety_redline"
    await draft_store.save(member_id, draft_id, payload)
    token = ConfirmationToken(TOKEN_SECRET).issue(draft_id, member_id, 300)

    result = await deliver(
        draft_id=draft_id,
        member_id=member_id,
        confirmation_token=token,
        token_secret=TOKEN_SECRET,
        engine=migrated_engine,
        draft_store=draft_store,
        llm_client=llm_client,
        prompt_loader=prompt_loader,
        outbound=outbound,
    )

    async with migrated_engine.connect() as conn:
        content = (
            (
                await conn.execute(
                    text("SELECT translations FROM event_content WHERE event_id = :id"),
                    {"id": result.event_id},
                )
            )
            .mappings()
            .one()
        )
    assert content["translations"] == {
        "en": TRANSLATED_TEXT,
        "back_translation": back_translated,
    }


async def test_deliver_non_redline_has_no_back_translation(
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    draft_store: DraftStore,
    fake_llm_client: AsyncMock,
    fake_pywa_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
) -> None:
    """A hard_standard event must not trigger the back-translation path."""
    space_id = seeded_space["space_id"]
    member_id = str(seeded_space["owner_id"])
    draft_id = "draft-nonredline"
    thread_id = uuid.uuid4()
    await draft_store.save(
        member_id, draft_id, _draft_payload(space_id=space_id, thread_id=thread_id)
    )
    token = ConfirmationToken(TOKEN_SECRET).issue(draft_id, member_id, 300)
    result = await deliver(
        draft_id=draft_id,
        member_id=member_id,
        confirmation_token=token,
        token_secret=TOKEN_SECRET,
        engine=migrated_engine,
        draft_store=draft_store,
        llm_client=fake_llm_client,
        prompt_loader=prompt_loader,
        outbound=outbound,
    )
    async with migrated_engine.connect() as conn:
        content = (
            (
                await conn.execute(
                    text("SELECT translations FROM event_content WHERE event_id = :id"),
                    {"id": result.event_id},
                )
            )
            .mappings()
            .one()
        )
    assert content["translations"] == {"en": TRANSLATED_TEXT}
    # Only one chat call: the translation. No back-translation round-trip.
    assert fake_llm_client.chat.call_count == 1


async def test_deliver_blocks_g3_violating_translation_and_keeps_draft(
    migrated_engine: AsyncEngine,
    seeded_space: dict[str, object],
    draft_store: DraftStore,
    fake_pywa_client: AsyncMock,
    prompt_loader: PromptLoader,
    outbound: OutboundClient,
) -> None:
    """BUG-1 runtime guard: a translated body carrying G3-forbidden language
    (a person judgement) must never be sent — deliver() raises, the draft
    survives for human review, and nothing reaches WhatsApp or the DB."""
    g3_text = "You are lazy and have a bad attitude"
    llm_client = AsyncMock()
    llm_client.chat.return_value = ChatResult(text=g3_text, prompt_tokens=1, completion_tokens=1)

    space_id = seeded_space["space_id"]
    owner_id = seeded_space["owner_id"]
    thread_id = uuid.uuid4()
    member_id = str(owner_id)
    draft_id = "draft-g3"
    await draft_store.save(
        member_id, draft_id, _draft_payload(space_id=space_id, thread_id=thread_id)
    )
    token = ConfirmationToken(TOKEN_SECRET).issue(draft_id, member_id, 300)

    with pytest.raises(G3ViolationError):
        await deliver(
            draft_id=draft_id,
            member_id=member_id,
            confirmation_token=token,
            token_secret=TOKEN_SECRET,
            engine=migrated_engine,
            draft_store=draft_store,
            llm_client=llm_client,
            prompt_loader=prompt_loader,
            outbound=outbound,
        )

    # Nothing was sent, nothing was written, and the draft is still there.
    fake_pywa_client.send_message.assert_not_called()
    async with migrated_engine.connect() as conn:
        count = (
            await conn.execute(
                text("SELECT count(*) FROM communication_event WHERE thread_id = :tid"),
                {"tid": thread_id},
            )
        ).scalar_one()
    assert count == 0
    assert await draft_store.get(member_id, draft_id) is not None
