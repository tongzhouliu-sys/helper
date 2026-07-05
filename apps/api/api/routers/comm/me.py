"""Employee self-view (V1.1 §4, §6.3, G2 transparency): /me/consensus is the
first self-serve surface for a helper to read the family standards that apply
to them, their own understanding state, and the reason behind each — entry +
state + reason, and nothing numeric (G1/G3). /me/export reuses the existing
helper-export job (E5-T05) as a self-service data-rights action (G4).
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import text

from api.auth.csrf import require_csrf
from api.auth.dependencies import get_current_web_member
from api.auth.session import SessionData

router = APIRouter(prefix="/me", tags=["me"])

#: worker.export.helper_export job name (duplicated across the api→worker
#: boundary, same as routers/exports.py).
_HELPER_EXPORT_JOB_NAME = "run_helper_export"


class ConsensusItem(BaseModel):
    entry_id: str
    canonical_text: str
    reason: str
    level: str
    state: str
    method: str | None = None
    confirmed_at: datetime | None = None


@router.get("/consensus", response_model=list[ConsensusItem])
async def my_consensus(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> list[ConsensusItem]:
    """The requesting member's own understanding state per published entry,
    with the reason. No score/rating/duration field exists here (G1/G3)."""
    member_id = uuid.UUID(member["member_id"])
    space_id = uuid.UUID(member["space_id"])
    async with request.app.state.db_engine.connect() as conn:
        rows = (
            (
                await conn.execute(
                    text(
                        "SELECT e.id AS entry_id, e.canonical_text, e.reason, e.level, "
                        "cs.state, cs.method, cs.confirmed_at "
                        "FROM consensus_state cs JOIN fkb_entry e ON e.id = cs.entry_id "
                        "WHERE cs.space_id = :space_id AND cs.helper_member_id = :member_id "
                        "ORDER BY e.level, e.canonical_text"
                    ),
                    {"space_id": space_id, "member_id": member_id},
                )
            )
            .mappings()
            .all()
        )
    return [
        ConsensusItem(
            entry_id=str(row["entry_id"]),
            canonical_text=row["canonical_text"],
            reason=row["reason"],
            level=row["level"],
            state=row["state"],
            method=row["method"],
            confirmed_at=row["confirmed_at"],
        )
        for row in rows
    ]


@router.post("/export", status_code=202, dependencies=[Depends(require_csrf)])
async def my_export(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> dict[str, str]:
    await request.app.state.arq_pool.enqueue_job(
        _HELPER_EXPORT_JOB_NAME,
        space_id=member["space_id"],
        member_id=member["member_id"],
    )
    return {"status": "export_enqueued"}
