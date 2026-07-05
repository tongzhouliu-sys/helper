"""Magic-link token (DEVELOPMENT_PLAN.md E7-T04): issue → one-time consume,
and replay/unknown resolving to nothing."""

import fakeredis
import pytest
from api.auth.magic_link import consume_magic_link, issue_magic_link


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


async def test_issue_then_consume_returns_wa_id_once(redis: fakeredis.FakeAsyncRedis) -> None:
    token = await issue_magic_link(redis, "wa-123")
    assert await consume_magic_link(redis, token) == "wa-123"
    # consumed: a second click / replay finds nothing.
    assert await consume_magic_link(redis, token) is None


async def test_consume_unknown_token_is_none(redis: fakeredis.FakeAsyncRedis) -> None:
    assert await consume_magic_link(redis, "not-a-real-token") is None


async def test_two_links_get_distinct_tokens(redis: fakeredis.FakeAsyncRedis) -> None:
    assert await issue_magic_link(redis, "wa-1") != await issue_magic_link(redis, "wa-1")
