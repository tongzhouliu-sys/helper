"""PDPA consent disclosure + member data deletion (§8, DEVELOPMENT_PLAN.md
E6-T05). The four-language disclosure text (infra/templates/
consent_disclosure.yaml) is what T0 carries on first contact; consent is
recorded structurally in audit_log (queryable per member). Deletion erases
a member's personal data — archiving their episodes (G4), redacting PII,
and clearing their consensus rows plus the space's media + vector index
(single-household scope, MVP).
"""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.export.storage import StorageProvider
from worker.tables import audit_log, consensus_state, employment_episode, fkb_embedding, member

DISCLOSURE_PATH = (
    Path(__file__).resolve().parents[4] / "infra" / "templates" / "consent_disclosure.yaml"
)

CONSENT_ACTION = "member_bound_consent_recorded"
DELETION_ACTION = "member_data_deleted"

DELETE_JOB_NAME = "run_delete_member_data"


def load_disclosure(path: Path = DISCLOSURE_PATH) -> dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        return dict(yaml.safe_load(f))


def disclosure_for(language: str, path: Path = DISCLOSURE_PATH) -> str:
    """The PDPA disclosure text for a language, falling back to en."""
    data = load_disclosure(path)
    texts = data["disclosure"]
    return str(texts.get(language) or texts["en"]).strip()


def consent_object_ref(member_id: UUID, language: str, version: str) -> str:
    # Structured, queryable consent record: who consented, in what language,
    # against which disclosure version.
    return json.dumps(
        {"member_id": str(member_id), "language": language, "disclosure_version": version}
    )


async def query_member_consent(engine: AsyncEngine, *, member_id: UUID) -> list[dict[str, Any]]:
    """All consent records for a member (§8: consent must be queryable)."""
    async with engine.connect() as conn:
        rows = (
            (
                await conn.execute(
                    select(audit_log).where(
                        audit_log.c.action == CONSENT_ACTION,
                        audit_log.c.object_ref.like(f'%"member_id": "{member_id}"%'),
                    )
                )
            )
            .mappings()
            .all()
        )
    return [dict(r) for r in rows]


async def delete_member_data(
    engine: AsyncEngine,
    storage: StorageProvider | None,
    *,
    space_id: UUID,
    member_id: UUID,
) -> dict[str, int]:
    """PDPA erasure for a member. Returns counts of what was cleared. Media
    storage objects are best-effort deleted where the provider supports it;
    the DB rows are always cleared."""
    now = datetime.now(UTC)
    cleared: dict[str, int] = {}

    async with engine.begin() as conn:
        # 1. Archive the member's episodes (arms G4 immutability, keeps the
        #    append-only communication record intact but frozen).
        episodes = (
            (
                await conn.execute(
                    select(employment_episode.c.id).where(
                        employment_episode.c.space_id == space_id,
                        employment_episode.c.helper_member_id == member_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        if episodes:
            await conn.execute(
                update(employment_episode)
                .where(employment_episode.c.id.in_(episodes))
                .values(status="archived", updated_at=now)
            )
        cleared["episodes_archived"] = len(episodes)

        # 2. Delete the member's personal consensus rows.
        res = await conn.execute(
            delete(consensus_state).where(
                consensus_state.c.space_id == space_id,
                consensus_state.c.helper_member_id == member_id,
            )
        )
        cleared["consensus_deleted"] = res.rowcount or 0

        # 3. Clear the space's media assets + vector index (searchable
        #    content). oss_key list is captured for storage cleanup below.
        media_keys = (
            (
                await conn.execute(
                    text("SELECT oss_key FROM media_asset WHERE space_id = :sid"),
                    {"sid": space_id},
                )
            )
            .scalars()
            .all()
        )
        await conn.execute(text("DELETE FROM media_asset WHERE space_id = :sid"), {"sid": space_id})
        cleared["media_deleted"] = len(media_keys)

        emb = await conn.execute(delete(fkb_embedding).where(fkb_embedding.c.space_id == space_id))
        cleared["embeddings_deleted"] = emb.rowcount or 0

        # 4. Redact the member's PII and mark deleted.
        await conn.execute(
            update(member)
            .where(member.c.id == member_id)
            .values(status="deleted", phone_enc=None, wa_id=f"deleted:{member_id}", updated_at=now)
        )

        # 5. Structured deletion audit record.
        await conn.execute(
            audit_log.insert().values(
                id=uuid.uuid4(),
                space_id=space_id,
                actor="system",
                action=DELETION_ACTION,
                object_ref=json.dumps({"member_id": str(member_id), "cleared": cleared}),
                ts=now,
            )
        )

    # 6. Best-effort storage cleanup (provider may not support delete).
    if storage is not None and hasattr(storage, "delete"):
        for key in media_keys:
            await storage.delete(key)

    return cleared


async def run_delete_member_data(ctx: dict[str, Any], *, space_id: str, member_id: str) -> None:
    """arq entrypoint (name == DELETE_JOB_NAME)."""
    await delete_member_data(
        ctx["db_engine"],
        ctx.get("storage"),
        space_id=UUID(space_id),
        member_id=UUID(member_id),
    )
