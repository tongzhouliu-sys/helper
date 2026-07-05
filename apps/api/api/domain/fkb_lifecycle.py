"""FKB entry lifecycle (§3.2 items 7/8/10, §6-F3): propose -> publish (or
revise -> a fresh version) -> retire. Publishing/revising only performs
the DB-transactional state change here and enqueues the async publish-
hook job — translation generation, embedding recompute, consensus_state
initialization, and level-derived confirmation-task dispatch are all
LLM/embedding-backed work that belongs on apps/worker
(worker.tasks.fkb_hooks), not blocking this request.
"""

import uuid
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from arq.connections import ArqRedis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from api.repositories.tables import fkb_entry

#: worker.tasks.fkb_hooks.run_fkb_publish_hooks — the job name enqueued
#: here; apps/worker isn't this task's directory, so registering that
#: function under this name is done from worker.tasks's own package.
PUBLISH_HOOK_JOB_NAME = "run_fkb_publish_hooks"


class EntryNotFoundError(Exception):
    """No fkb_entry with this id in this space."""


async def propose_entry(
    engine: AsyncEngine,
    *,
    space_id: UUID,
    layer: str,
    level: str,
    canonical_text: str,
    reason: str,
    source: str,
) -> UUID:
    entry_id = uuid.uuid4()
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.execute(
            fkb_entry.insert().values(
                id=entry_id,
                space_id=space_id,
                layer=layer,
                level=level,
                canonical_text=canonical_text,
                reason=reason,
                source=source,
                version=1,
                parent_id=None,
                status="proposed",
                created_at=now,
                updated_at=now,
            )
        )
    return entry_id


async def _get_entry_or_raise(
    engine: AsyncEngine, *, space_id: UUID, entry_id: UUID
) -> dict[str, Any]:
    async with engine.connect() as conn:
        row = (
            (
                await conn.execute(
                    select(fkb_entry).where(
                        fkb_entry.c.id == entry_id, fkb_entry.c.space_id == space_id
                    )
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise EntryNotFoundError(str(entry_id))
    return dict(row)


async def publish_entry(
    engine: AsyncEngine, arq_pool: ArqRedis, *, space_id: UUID, entry_id: UUID
) -> None:
    await _get_entry_or_raise(engine, space_id=space_id, entry_id=entry_id)
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.execute(
            update(fkb_entry)
            .where(fkb_entry.c.id == entry_id)
            .values(status="published", updated_at=now)
        )
    await arq_pool.enqueue_job(
        PUBLISH_HOOK_JOB_NAME, entry_id=str(entry_id), space_id=str(space_id)
    )


async def revise_entry(
    engine: AsyncEngine,
    arq_pool: ArqRedis,
    *,
    space_id: UUID,
    entry_id: UUID,
    canonical_text: str,
    reason: str,
) -> UUID:
    """Revision = a new version, published fresh; the old version is
    marked superseded and stays queryable (§3.2 item 8: "旧版留痕"),
    linked via parent_id."""
    old = await _get_entry_or_raise(engine, space_id=space_id, entry_id=entry_id)
    new_id = uuid.uuid4()
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.execute(
            update(fkb_entry)
            .where(fkb_entry.c.id == entry_id)
            .values(status="superseded", updated_at=now)
        )
        await conn.execute(
            fkb_entry.insert().values(
                id=new_id,
                space_id=space_id,
                layer=old["layer"],
                level=old["level"],
                canonical_text=canonical_text,
                reason=reason,
                source=old["source"],
                version=old["version"] + 1,
                parent_id=old["id"],
                status="published",
                created_at=now,
                updated_at=now,
            )
        )
    await arq_pool.enqueue_job(PUBLISH_HOOK_JOB_NAME, entry_id=str(new_id), space_id=str(space_id))
    return new_id


async def retire_entry(engine: AsyncEngine, *, space_id: UUID, entry_id: UUID) -> None:
    await _get_entry_or_raise(engine, space_id=space_id, entry_id=entry_id)
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.execute(
            update(fkb_entry)
            .where(fkb_entry.c.id == entry_id)
            .values(status="retired", updated_at=now)
        )
