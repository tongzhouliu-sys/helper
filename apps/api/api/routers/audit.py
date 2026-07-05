"""Audit log (§7.2 "GET /audit"): read-only by construction — only a GET
handler is ever registered at this path, so any other method returns
405 straight from FastAPI/Starlette's own routing, with no extra code.
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.repositories.tables import audit_log

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditLogResponse(BaseModel):
    id: UUID
    actor: str
    action: str
    object_ref: str
    ts: datetime


@router.get("", response_model=list[AuditLogResponse])
async def list_audit_log(
    request: Request, session: SessionData = Depends(get_current_member)
) -> list[AuditLogResponse]:
    space_id = UUID(session["space_id"])
    async with request.app.state.db_engine.connect() as conn:
        rows = (
            (
                await conn.execute(
                    select(audit_log)
                    .where(audit_log.c.space_id == space_id)
                    .order_by(audit_log.c.ts.desc())
                )
            )
            .mappings()
            .all()
        )
    return [AuditLogResponse(**row) for row in rows]
