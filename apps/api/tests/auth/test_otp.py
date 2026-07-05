"""OTP issue/verify acceptance case (DEVELOPMENT_PLAN.md E4-T01): a
6-digit code, consumed on successful verification so it can't replay.
"""

import fakeredis
import pytest
from api.auth.otp import generate_otp_code, issue_otp, verify_otp


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


def test_generate_otp_code_is_six_digits() -> None:
    code = generate_otp_code()
    assert len(code) == 6
    assert code.isdigit()


async def test_issue_then_verify_succeeds(redis: fakeredis.FakeAsyncRedis) -> None:
    code = await issue_otp(redis, "wa-1")
    assert await verify_otp(redis, "wa-1", code) is True


async def test_verify_with_wrong_code_fails(redis: fakeredis.FakeAsyncRedis) -> None:
    await issue_otp(redis, "wa-1")
    assert await verify_otp(redis, "wa-1", "000000") is False


async def test_verify_consumes_the_code_so_it_cannot_replay(
    redis: fakeredis.FakeAsyncRedis,
) -> None:
    code = await issue_otp(redis, "wa-1")
    assert await verify_otp(redis, "wa-1", code) is True
    assert await verify_otp(redis, "wa-1", code) is False


async def test_verify_with_no_issued_code_fails(redis: fakeredis.FakeAsyncRedis) -> None:
    assert await verify_otp(redis, "never-requested", "123456") is False
