"""Employee data export (§3.4-G4, §7.2 "POST /export/helper/{member_id}"):
enqueues a worker job that packs the helper's related records (events,
consensus, summaries) into JSON + PDF stored via the StorageProvider. The
build/render runs in the worker (worker.export.helper_export); this router
just validates the target member is in the space and schedules the job.

GET /export/helper/{member_id} (E10-T13) is the console-side status
query: it reads the same Redis export-state key the worker writes, so an
owner can see a helper's latest pack and link its PDF download.
"""

import json
from datetime import datetime
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.repositories.tables import member

router = APIRouter(prefix="/export", tags=["export"])

#: worker.export.helper_export.HELPER_EXPORT_JOB_NAME (duplicated across the
#: api/worker boundary, same as fkb_import / onboarding).
_HELPER_EXPORT_JOB_NAME = "run_helper_export"

#: Redis key of the helper's latest export pack refs — written by the worker
#: job, read here. Mirrors worker.export.helper_export.EXPORT_STATE_TTL_SECONDS.
_EXPORT_STATE_KEY_PREFIX = "exports:helper:"
_EXPORT_STATE_TTL_SECONDS = 60 * 60 * 24 * 30


def _export_state_key(member_id: str) -> str:
    return f"{_EXPORT_STATE_KEY_PREFIX}{member_id}"


class ExportState(BaseModel):
    status: str  # "ready" | "pending" | "never"
    json_ref: str | None = None
    pdf_ref: str | None = None
    exported_at: datetime | None = None


async def _find_helper(conn: AsyncConnection, member_id: UUID, space_id: UUID) -> None:
    """Raise 404 unless member_id names a helper inside the session's space."""
    row = (
        await conn.execute(
            select(member.c.id).where(
                member.c.id == member_id,
                member.c.space_id == space_id,
                member.c.role == "helper",
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="helper not found in space")


@router.get("/helper/{member_id}", response_model=ExportState)
async def helper_export_state(
    member_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> ExportState:
    """The helper's latest export pack, for the owner's console (E10-T13).
    Mirrors the self-service /me/export state surface: "never" until the
    worker records refs, then "ready" with download links. No evaluation
    field exists here (G1)."""
    space_id = UUID(session["space_id"])
    async with request.app.state.db_engine.connect() as conn:
        await _find_helper(conn, member_id, space_id)

    raw = await request.app.state.redis_main.get(_export_state_key(str(member_id)))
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


@router.get("/helper/{member_id}/download")
async def helper_export_download(
    member_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> FileResponse:
    """Serve the helper's latest export PDF to the console owner (E10-T13),
    mirroring the self-service /me/export/download endpoint."""
    space_id = UUID(session["space_id"])
    async with request.app.state.db_engine.connect() as conn:
        await _find_helper(conn, member_id, space_id)

    raw = await request.app.state.redis_main.get(_export_state_key(str(member_id)))
    if raw is None:
        raise HTTPException(status_code=404, detail="no export pack yet")
    state = json.loads(raw)
    pdf_ref = state.get("pdf_ref")
    if not pdf_ref:
        raise HTTPException(status_code=404, detail="no export PDF yet")
    if not Path(pdf_ref).is_file():
        raise HTTPException(status_code=404, detail="export pack not found on storage")
    return FileResponse(pdf_ref, media_type="application/pdf", filename="helper-records-export.pdf")


@router.post("/helper/{member_id}", status_code=202)
async def export_helper(
    member_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> dict[str, str]:
    space_id = UUID(session["space_id"])
    async with request.app.state.db_engine.connect() as conn:
        await _find_helper(conn, member_id, space_id)

    await request.app.state.arq_pool.enqueue_job(
        _HELPER_EXPORT_JOB_NAME, space_id=str(space_id), helper_member_id=str(member_id)
    )
    return {"status": "scheduled"}
