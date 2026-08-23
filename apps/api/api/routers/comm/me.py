"""Employee self-view (V1.1 §4, §6.3, G2 transparency): /me/consensus is the
first self-serve surface for a helper to read the family standards that apply
to them, their own understanding state, and the reason behind each — entry +
state + reason, and nothing numeric (G1/G3). /me/export reuses the existing
helper-export job (E5-T05) as a self-service data-rights action (G4), and
reports + serves the produced pack (E10-T10).
"""

import json
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select, text

from api.auth.csrf import require_csrf
from api.auth.dependencies import get_current_web_member
from api.auth.session import SessionData
from api.repositories.tables import member as member_table

router = APIRouter(prefix="/me", tags=["me"])

#: worker.export.helper_export job name (duplicated across the api→worker
#: boundary, same as routers/exports.py).
_HELPER_EXPORT_JOB_NAME = "run_helper_export"

#: Redis key of the helper's latest export pack refs — written by the worker
#: job, read here. Mirrors worker.export.helper_export.EXPORT_STATE_TTL_SECONDS.
_EXPORT_STATE_KEY_PREFIX = "exports:helper:"
_EXPORT_STATE_TTL_SECONDS = 60 * 60 * 24 * 30


def _export_state_key(member_id: str) -> str:
    return f"{_EXPORT_STATE_KEY_PREFIX}{member_id}"


class MeResponse(BaseModel):
    member_id: str
    space_id: str
    role: str
    preferred_language: str
    wa_bound: bool


@router.get("", response_model=MeResponse)
async def me(request: Request, member: SessionData = Depends(get_current_web_member)) -> MeResponse:
    """The requesting member's own identity (V1.1 §6.1): role drives the
    landing split (owner→workbench, helper→PWA, agency refused), and
    preferred_language / wa_bound inform the client. No last_seen_at (G1)."""
    member_id = uuid.UUID(member["member_id"])
    async with request.app.state.db_engine.connect() as conn:
        row = (
            await conn.execute(
                select(
                    member_table.c.role,
                    member_table.c.preferred_language,
                    member_table.c.wa_id,
                ).where(member_table.c.id == member_id)
            )
        ).first()
    if row is None:
        raise HTTPException(status_code=401, detail="member not found")
    role, preferred_language, wa_id = row[0], row[1], row[2]
    if role == "agency_contact":
        # Agency has no Web identity (V1.1 §6.1) — defensive even though the
        # login path never issues an agency session.
        raise HTTPException(status_code=403, detail="agency has no Web identity")
    return MeResponse(
        member_id=str(member_id),
        space_id=member["space_id"],
        role=role,
        preferred_language=preferred_language,
        wa_bound=wa_id is not None,
    )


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
    # job signature is run_helper_export(space_id, helper_member_id=...) —
    # the parameter name mismatch here previously failed the job at runtime
    # (E10-T10): always pass helper_member_id.
    await request.app.state.arq_pool.enqueue_job(
        _HELPER_EXPORT_JOB_NAME,
        space_id=member["space_id"],
        helper_member_id=member["member_id"],
    )
    return {"status": "export_enqueued"}


class ExportState(BaseModel):
    status: str  # "ready" | "pending" | "never"
    json_ref: str | None = None
    pdf_ref: str | None = None
    exported_at: datetime | None = None


@router.get("/export", response_model=ExportState)
async def my_export_state(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> ExportState:
    """The helper's latest self-service export pack (E10-T10). "pending"
    covers a just-enqueued job whose refs aren't in Redis yet; "never" means
    no export has completed. G1: no evaluation field exists here."""
    raw = await request.app.state.redis_main.get(_export_state_key(member["member_id"]))
    if raw is None:
        return ExportState(status="never")
    state = json.loads(raw)
    return ExportState(
        status="ready",
        json_ref=state.get("json_ref"),
        pdf_ref=state.get("pdf_ref"),
        exported_at=datetime.fromisoformat(state["exported_at"])
        if state.get("exported_at")
        else None,
    )


@router.get("/export/download")
async def my_export_download(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> FileResponse:
    """Serve the latest export PDF. LocalStorage export_ref is a filesystem
    path (dev/single-host); a production OSS provider returns a URL the
    console links directly (same posture as summaries download)."""
    raw = await request.app.state.redis_main.get(_export_state_key(member["member_id"]))
    if raw is None:
        raise HTTPException(status_code=404, detail="no export pack yet")
    state = json.loads(raw)
    pdf_ref = state.get("pdf_ref")
    if not pdf_ref:
        raise HTTPException(status_code=404, detail="no export PDF yet")
    if not Path(pdf_ref).is_file():
        raise HTTPException(status_code=404, detail="export pack not found on storage")
    return FileResponse(
        pdf_ref, media_type="application/pdf", filename="my-records-export.pdf"
    )
