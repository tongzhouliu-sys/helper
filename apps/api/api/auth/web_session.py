"""Web session with refresh-token rotation (V1.1 §5, P14).

Access is a short-lived opaque token (Redis, reusing the console session
store); refresh is an opaque token whose SHA-256 hash is stored in
auth_session (migration 0003). Refreshing *rotates*: the presented refresh
row is revoked and a fresh row + token pair issued, so a replayed old
refresh token — its row now revoked — is rejected. Logout revokes one
session; revoke-all revokes every session for the member (全设备吊销) and
evicts their live access tokens at once.
"""

import hashlib
import secrets
from collections.abc import Awaitable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

from redis.asyncio import Redis
from sqlalchemy import insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine

from api.auth.session import SESSION_TTL_SECONDS, create_session, delete_session
from api.auth.tables import auth_session

#: Refresh (and thus a silent-renewal chain) lives 30 days.
REFRESH_TTL_SECONDS = 30 * 24 * 3600

#: Per-member set of live access tokens, so revoke-all can evict them all.
_MEMBER_ACCESS_SET_PREFIX = "web_access_by_member:"


def _member_access_set(member_id: UUID) -> str:
    return f"{_MEMBER_ACCESS_SET_PREFIX}{member_id}"


def _hash_refresh(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class WebSessionTokens:
    access_token: str
    refresh_token: str
    session_id: UUID
    member_id: UUID
    space_id: UUID


async def _issue_access(redis_main: Redis, member_id: UUID, space_id: UUID) -> str:
    token = await create_session(redis_main, member_id=member_id, space_id=space_id)
    await cast("Awaitable[int]", redis_main.sadd(_member_access_set(member_id), token))
    await redis_main.expire(_member_access_set(member_id), SESSION_TTL_SECONDS)
    return token


async def create_web_session(
    redis_main: Redis,
    engine: AsyncEngine,
    *,
    member_id: UUID,
    space_id: UUID,
    device: str | None = None,
) -> WebSessionTokens:
    session_id = uuid4()
    refresh_token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.execute(
            insert(auth_session).values(
                id=session_id,
                member_id=member_id,
                refresh_hash=_hash_refresh(refresh_token),
                device=device,
                created_at=now,
                expires_at=now + timedelta(seconds=REFRESH_TTL_SECONDS),
            )
        )
    access_token = await _issue_access(redis_main, member_id, space_id)
    return WebSessionTokens(
        access_token=access_token,
        refresh_token=refresh_token,
        session_id=session_id,
        member_id=member_id,
        space_id=space_id,
    )


async def rotate_refresh(
    redis_main: Redis,
    engine: AsyncEngine,
    refresh_token: str,
    *,
    device: str | None = None,
) -> WebSessionTokens | None:
    """Validate the presented refresh token against a live auth_session row,
    revoke it, and issue a fresh session. Returns None when the token is
    unknown / already-revoked / expired (a replayed old token lands here)."""
    refresh_hash = _hash_refresh(refresh_token)
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        row = (
            (
                await conn.execute(
                    select(auth_session.c.id, auth_session.c.member_id).where(
                        auth_session.c.refresh_hash == refresh_hash,
                        auth_session.c.revoked_at.is_(None),
                        auth_session.c.expires_at > now,
                    )
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            return None
        member_id = row["member_id"]
        space_row = (
            await conn.execute(
                text("SELECT space_id FROM member WHERE id = :member_id"),
                {"member_id": member_id},
            )
        ).first()
        if space_row is None:
            return None
        space_id = space_row[0]

        await conn.execute(
            update(auth_session).where(auth_session.c.id == row["id"]).values(revoked_at=now)
        )
        new_session_id = uuid4()
        new_refresh = secrets.token_urlsafe(32)
        await conn.execute(
            insert(auth_session).values(
                id=new_session_id,
                member_id=member_id,
                refresh_hash=_hash_refresh(new_refresh),
                device=device,
                created_at=now,
                expires_at=now + timedelta(seconds=REFRESH_TTL_SECONDS),
            )
        )
    access_token = await _issue_access(redis_main, member_id, space_id)
    return WebSessionTokens(
        access_token=access_token,
        refresh_token=new_refresh,
        session_id=new_session_id,
        member_id=member_id,
        space_id=space_id,
    )


async def revoke_session(
    redis_main: Redis,
    engine: AsyncEngine,
    *,
    refresh_token: str | None,
    access_token: str | None,
) -> None:
    """Logout one device: revoke the auth_session row for this refresh token
    and drop this access token. Both are best-effort / idempotent."""
    member_id: UUID | None = None
    if refresh_token is not None:
        now = datetime.now(UTC)
        async with engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        select(auth_session.c.member_id).where(
                            auth_session.c.refresh_hash == _hash_refresh(refresh_token),
                            auth_session.c.revoked_at.is_(None),
                        )
                    )
                )
                .mappings()
                .first()
            )
            if row is not None:
                member_id = row["member_id"]
            await conn.execute(
                update(auth_session)
                .where(auth_session.c.refresh_hash == _hash_refresh(refresh_token))
                .values(revoked_at=now)
            )
    if access_token is not None:
        await delete_session(redis_main, access_token)
        if member_id is not None:
            await cast(
                "Awaitable[int]", redis_main.srem(_member_access_set(member_id), access_token)
            )


async def revoke_all_sessions(redis_main: Redis, engine: AsyncEngine, member_id: UUID) -> None:
    """Global revoke (全设备吊销): revoke every live auth_session row for the
    member and immediately evict all of their live access tokens."""
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.execute(
            update(auth_session)
            .where(
                auth_session.c.member_id == member_id,
                auth_session.c.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
    tokens = await cast("Awaitable[set[bytes]]", redis_main.smembers(_member_access_set(member_id)))
    for token in tokens:
        await delete_session(redis_main, token.decode() if isinstance(token, bytes) else token)
    await redis_main.delete(_member_access_set(member_id))
