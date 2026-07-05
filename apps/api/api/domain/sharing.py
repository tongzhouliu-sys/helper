"""Directed sharing to the agency (§3.4-G5): granting an agency view of a
thread or monthly summary and recording that grant as a both-parties-
visible notice happen in ONE transaction — the share_grant row and its
system notice communication_event are written together, and if either
fails the whole thing rolls back (G5: no silent share without a trace, no
orphan notice without a grant). Agency access itself is mediated entirely
by the resulting share_grant rows (api.repositories.events/summaries).
"""

import uuid
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from api.repositories.tables import communication_event, share_grant, summary


class ShareObjectNotFoundError(Exception):
    """The thread/summary being shared doesn't exist in this space."""


async def _resolve_episode_id(
    engine: AsyncEngine, *, space_id: UUID, scope: str, object_id: UUID
) -> UUID:
    async with engine.connect() as conn:
        if scope == "summary":
            row = (
                await conn.execute(
                    select(summary.c.episode_id).where(
                        summary.c.id == object_id, summary.c.space_id == space_id
                    )
                )
            ).first()
        else:  # thread
            row = (
                await conn.execute(
                    select(communication_event.c.episode_id)
                    .where(
                        communication_event.c.thread_id == object_id,
                        communication_event.c.space_id == space_id,
                    )
                    .limit(1)
                )
            ).first()
    if row is None:
        raise ShareObjectNotFoundError(f"{scope} {object_id} not found in space")
    return UUID(str(row.episode_id))


async def create_share_grant(
    engine: AsyncEngine,
    *,
    space_id: UUID,
    granted_by: UUID,
    scope: str,
    object_id: UUID,
) -> UUID:
    """Atomically write the system notice event + the share_grant that
    references it. Raises ShareObjectNotFoundError if the object isn't in
    the space; any DB failure inside rolls back both writes."""
    episode_id = await _resolve_episode_id(
        engine, space_id=space_id, scope=scope, object_id=object_id
    )
    now = datetime.now(UTC)
    notice_event_id = uuid.uuid4()
    grant_id = uuid.uuid4()

    async with engine.begin() as conn:
        await conn.execute(
            communication_event.insert().values(
                id=notice_event_id,
                space_id=space_id,
                episode_id=episode_id,
                thread_id=uuid.uuid4(),
                event_type="system",
                initiator_id=granted_by,
                visibility="both",
                related_entries=[],
                state="closed",
                delivered_at=now,
            )
        )
        await conn.execute(
            share_grant.insert().values(
                id=grant_id,
                space_id=space_id,
                scope=scope,
                target="agency",
                object_id=object_id,
                granted_by=granted_by,
                notice_event_id=notice_event_id,
                created_at=now,
            )
        )
    return grant_id
