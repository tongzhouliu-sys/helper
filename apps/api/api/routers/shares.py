"""Directed sharing (§3.4-G5, §7.2 "POST /shares"): the owner grants the
agency a view of a thread or monthly summary. The grant + its both-
visible system notice are written atomically (api.domain.sharing); GET
lists the space's grants (the notice trail itself), which agency callers
never see (they only receive the shared content, via the events/summaries
repositories).
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.domain.sharing import ShareObjectNotFoundError, create_share_grant
from api.repositories.tables import share_grant

router = APIRouter(prefix="/shares", tags=["shares"])

_VALID_SCOPES = frozenset({"thread", "summary"})


class ShareCreateRequest(BaseModel):
    scope: str
    object_id: UUID


class ShareResponse(BaseModel):
    id: UUID
    space_id: UUID
    scope: str
    target: str
    object_id: UUID
    granted_by: UUID
    notice_event_id: UUID
    created_at: datetime


@router.post("", response_model=ShareResponse, status_code=201)
async def create_share(
    payload: ShareCreateRequest,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> ShareResponse:
    if payload.scope not in _VALID_SCOPES:
        raise HTTPException(status_code=422, detail=f"invalid scope: {payload.scope!r}")
    space_id = UUID(session["space_id"])
    member_id = UUID(session["member_id"])
    try:
        grant_id = await create_share_grant(
            request.app.state.db_engine,
            space_id=space_id,
            granted_by=member_id,
            scope=payload.scope,
            object_id=payload.object_id,
        )
    except ShareObjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    async with request.app.state.db_engine.connect() as conn:
        row = (
            (await conn.execute(select(share_grant).where(share_grant.c.id == grant_id)))
            .mappings()
            .one()
        )
    return ShareResponse(**row)


@router.get("", response_model=list[ShareResponse])
async def list_shares(
    request: Request, session: SessionData = Depends(get_current_member)
) -> list[ShareResponse]:
    space_id = UUID(session["space_id"])
    async with request.app.state.db_engine.connect() as conn:
        rows = (
            (await conn.execute(select(share_grant).where(share_grant.c.space_id == space_id)))
            .mappings()
            .all()
        )
    return [ShareResponse(**row) for row in rows]
