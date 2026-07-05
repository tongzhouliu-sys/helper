"""Console session token acceptance case (DEVELOPMENT_PLAN.md E4-T01):
create/lookup round-trip and an unknown token resolving to nothing.
"""

import uuid

import fakeredis
import pytest
from api.auth.session import create_session, get_session


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


async def test_create_then_get_session_round_trips(redis: fakeredis.FakeAsyncRedis) -> None:
    member_id = uuid.uuid4()
    space_id = uuid.uuid4()

    token = await create_session(redis, member_id=member_id, space_id=space_id)
    session = await get_session(redis, token)

    assert session is not None
    assert session["member_id"] == str(member_id)
    assert session["space_id"] == str(space_id)


async def test_unknown_token_resolves_to_none(redis: fakeredis.FakeAsyncRedis) -> None:
    assert await get_session(redis, "not-a-real-token") is None


async def test_two_sessions_get_distinct_tokens(redis: fakeredis.FakeAsyncRedis) -> None:
    member_id, space_id = uuid.uuid4(), uuid.uuid4()
    first = await create_session(redis, member_id=member_id, space_id=space_id)
    second = await create_session(redis, member_id=member_id, space_id=space_id)
    assert first != second
