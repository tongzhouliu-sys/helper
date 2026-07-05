"""Cycle summaries console API (§6-F4, §7.2): list summaries (owner
view), confirm a draft (HITL, §6-F4), enqueue the monthly PDF export
(worker renders + delivers, E5-T02), and download the produced PDF. The
export build/deliver runs in the worker; this router schedules it and
serves the stored artifact.
"""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select, update

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.repositories.summaries import SummaryRepository
from api.repositories.tables import summary
from api.repositories.visibility import Viewer, ViewerContext

router = APIRouter(prefix="/summaries", tags=["summaries"])

#: worker.export.summary_export.MONTHLY_EXPORT_JOB_NAME (duplicated across
#: the api/worker boundary, same as every other handoff).
_MONTHLY_EXPORT_JOB_NAME = "run_export_monthly_summary"


class SummaryResponse(BaseModel):
    id: UUID
    space_id: UUID
    episode_id: UUID
    period_type: str
    range_start: date
    range_end: date
    sections: dict[str, Any]
    status: str
    export_ref: str | None


@router.get("", response_model=list[SummaryResponse])
async def list_summaries(
    request: Request, session: SessionData = Depends(get_current_member)
) -> list[SummaryResponse]:
    repo = SummaryRepository(request.app.state.db_engine)
    viewer = ViewerContext(space_id=UUID(session["space_id"]), role=Viewer.OWNER)
    rows = await repo.list_visible(viewer)
    return [SummaryResponse(**row) for row in rows]


async def _fetch(request: Request, space_id: UUID, summary_id: UUID) -> SummaryResponse:
    async with request.app.state.db_engine.connect() as conn:
        row = (
            (
                await conn.execute(
                    select(summary).where(
                        summary.c.id == summary_id, summary.c.space_id == space_id
                    )
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise HTTPException(status_code=404, detail="summary not found")
    return SummaryResponse(**row)


@router.post("/{summary_id}/confirm", response_model=SummaryResponse)
async def confirm_summary(
    summary_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> SummaryResponse:
    space_id = UUID(session["space_id"])
    async with request.app.state.db_engine.begin() as conn:
        row = (
            await conn.execute(
                select(summary.c.id).where(
                    summary.c.id == summary_id, summary.c.space_id == space_id
                )
            )
        ).first()
        if row is None:
            raise HTTPException(status_code=404, detail="summary not found")
        await conn.execute(
            update(summary)
            .where(summary.c.id == summary_id)
            .values(status="confirmed", updated_at=datetime.now(UTC))
        )
    return await _fetch(request, space_id, summary_id)


@router.post("/{summary_id}/export", status_code=202)
async def export_summary(
    summary_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> dict[str, str]:
    space_id = UUID(session["space_id"])
    await _fetch(request, space_id, summary_id)  # 404 if not in space
    await request.app.state.arq_pool.enqueue_job(
        _MONTHLY_EXPORT_JOB_NAME, summary_id=str(summary_id)
    )
    return {"status": "scheduled"}


@router.get("/{summary_id}/export/download")
async def download_summary_pdf(
    summary_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> FileResponse:
    space_id = UUID(session["space_id"])
    row = await _fetch(request, space_id, summary_id)
    # LocalStorage export_ref is a filesystem path (dev/single-host); a
    # production OSS provider returns a URL the console links directly.
    if not row.export_ref or not Path(row.export_ref).is_file():
        raise HTTPException(status_code=404, detail="no exported PDF for this summary yet")
    return FileResponse(
        row.export_ref, media_type="application/pdf", filename=f"summary-{summary_id}.pdf"
    )
