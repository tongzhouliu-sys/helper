"""Web Push sender + WebPort offline branch (DEVELOPMENT_PLAN.md E7-T11):
subscribe → offline → push; 410 cleanup; non-whitelisted type refused
(V1.1 §6.5). Needs Postgres (push_subscription) + fakeredis."""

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
from schemas.enums import RealtimeEventType
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from worker.channel.push import (
    PushGone,
    PushRejectedError,
    WebPushSender,
    sse_presence_key,
)
from worker.channel.web import WebPort
from worker.realtime.publisher import realtime_recent_key

REPO_ROOT = Path(__file__).resolve().parents[4]
ALEMBIC_INI = REPO_ROOT / "infra" / "alembic" / "alembic.ini"
DEFAULT_DATABASE_URL = "postgresql+psycopg://household:household@localhost:5432/household"


class _StubProvider:
    def __init__(self, gone_endpoints: tuple[str, ...] = ()) -> None:
        self.sent: list[tuple[str, str]] = []
        self._gone = set(gone_endpoints)

    async def send(self, *, endpoint: str, p256dh: str, auth: str, payload: str) -> None:
        if endpoint in self._gone:
            raise PushGone(endpoint)
        self.sent.append((endpoint, payload))


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    try:
        with psycopg.connect(
            url.replace("postgresql+psycopg://", "postgresql://"), connect_timeout=2
        ):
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


async def _seed_member(engine: AsyncEngine) -> uuid.UUID:
    space_id, member_id = uuid.uuid4(), uuid.uuid4()
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO household_space (id, canonical_language) VALUES (:id, 'zh')"),
            {"id": space_id},
        )
        await conn.execute(
            text(
                "INSERT INTO member (id, space_id, role, preferred_language, wa_id, status) "
                "VALUES (:id, :space_id, 'owner', 'zh', :wa, 'active')"
            ),
            {"id": member_id, "space_id": space_id, "wa": f"wa-{member_id}"},
        )
    return member_id


async def _add_subscription(engine: AsyncEngine, member_id: uuid.UUID, endpoint: str) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO push_subscription (id, member_id, endpoint, p256dh, auth) "
                "VALUES (:id, :member_id, :endpoint, 'p', 'a')"
            ),
            {"id": uuid.uuid4(), "member_id": member_id, "endpoint": endpoint},
        )


async def _sub_count(engine: AsyncEngine, member_id: uuid.UUID) -> int:
    async with engine.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT count(*) FROM push_subscription WHERE member_id = :id"),
                {"id": member_id},
            )
        ).one()
    return int(row[0])


async def test_push_to_member_delivers_to_all_subscriptions(migrated_engine: AsyncEngine) -> None:
    member_id = await _seed_member(migrated_engine)
    await _add_subscription(migrated_engine, member_id, "https://push.example/a")
    await _add_subscription(migrated_engine, member_id, "https://push.example/b")
    provider = _StubProvider()

    delivered = await WebPushSender(provider).push_to_member(
        migrated_engine,
        str(member_id),
        event_type=RealtimeEventType.EVENT_DELIVERED,
        ref_id="evt-1",
    )

    assert delivered == 2
    assert {e for e, _ in provider.sent} == {"https://push.example/a", "https://push.example/b"}
    assert json.loads(provider.sent[0][1])["type"] == "event.delivered"


async def test_410_gone_subscription_is_pruned(migrated_engine: AsyncEngine) -> None:
    member_id = await _seed_member(migrated_engine)
    await _add_subscription(migrated_engine, member_id, "https://push.example/dead")
    provider = _StubProvider(gone_endpoints=("https://push.example/dead",))

    delivered = await WebPushSender(provider).push_to_member(
        migrated_engine,
        str(member_id),
        event_type=RealtimeEventType.EVENT_DELIVERED,
        ref_id="evt-1",
    )

    assert delivered == 0
    assert await _sub_count(migrated_engine, member_id) == 0  # pruned


async def test_non_whitelisted_type_is_refused(migrated_engine: AsyncEngine) -> None:
    member_id = await _seed_member(migrated_engine)
    with pytest.raises(PushRejectedError):
        await WebPushSender(_StubProvider()).push_to_member(
            migrated_engine, str(member_id), event_type="operational.reminder", ref_id="x"
        )


async def test_webport_pushes_only_when_offline(migrated_engine: AsyncEngine) -> None:
    member_id = await _seed_member(migrated_engine)
    await _add_subscription(migrated_engine, member_id, "https://push.example/a")
    redis = fakeredis.FakeAsyncRedis()
    provider = _StubProvider()
    port = WebPort(redis, engine=migrated_engine, push_sender=WebPushSender(provider))
    event_id = uuid.uuid4()

    # offline: no SSE presence key → push fires (plus the SSE publish).
    await port.publish_delivered(member_id=member_id, event_id=event_id)
    assert len(provider.sent) == 1
    assert await redis.zcard(realtime_recent_key(str(member_id))) == 1

    # online: presence key present → SSE only, no push.
    await redis.set(sse_presence_key(str(member_id)), "1")
    await port.publish_delivered(member_id=member_id, event_id=uuid.uuid4())
    assert len(provider.sent) == 1  # unchanged
