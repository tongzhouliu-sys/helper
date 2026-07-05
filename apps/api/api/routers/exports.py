"""Employee data export (§3.4-G4, §7.2 "POST /export/helper/{member_id}"):
enqueues a worker job that packs the helper's related records (events,
consensus, summaries) into JSON + PDF stored via the StorageProvider. The
build/render runs in the worker (worker.export.helper_export); this router
just validates the target member is in the space and schedules the job.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.repositories.tables import member

router = APIRouter(prefix="/export", tags=["export"])

#: worker.export.helper_export.HELPER_EXPORT_JOB_NAME (duplicated across the
#: api/worker boundary, same as fkb_import / onboarding).
_HELPER_EXPORT_JOB_NAME = "run_helper_export"


@router.post("/helper/{member_id}", status_code=202)
async def export_helper(
    member_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> dict[str, str]:
    space_id = UUID(session["space_id"])
    async with request.app.state.db_engine.connect() as conn:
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

    await request.app.state.arq_pool.enqueue_job(
        _HELPER_EXPORT_JOB_NAME, space_id=str(space_id), helper_member_id=str(member_id)
    )
    return {"status": "scheduled"}
