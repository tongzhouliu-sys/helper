"""Space configuration (§7.2 "GET/PATCH /space"): language set and
canonical language, scoped to the authenticated member's own space —
a single-tenant console, no cross-space view exists here. Writes are
audited (02 §8「控制台全部写操作入账」).
"""

import uuid
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select, update

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.repositories.tables import audit_log, household_space

router = APIRouter(prefix="/space", tags=["space"])

_SPACE_UPDATE_ACTION = "update_space_config"


class SpaceResponse(BaseModel):
    id: UUID
    canonical_language: str
    language_set: list[str]
    config: dict[str, Any]


class SpaceUpdateRequest(BaseModel):
    canonical_language: str | None = None
    language_set: list[str] | None = None


@router.get("", response_model=SpaceResponse)
async def get_space(
    request: Request, session: SessionData = Depends(get_current_member)
) -> SpaceResponse:
    space_id = UUID(session["space_id"])
    async with request.app.state.db_engine.connect() as conn:
        row = (
            (await conn.execute(select(household_space).where(household_space.c.id == space_id)))
            .mappings()
            .one()
        )
    return SpaceResponse(**row)


@router.patch("", response_model=SpaceResponse)
async def patch_space(
    payload: SpaceUpdateRequest,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> SpaceResponse:
    space_id = UUID(session["space_id"])
    values = payload.model_dump(exclude_none=True)
    async with request.app.state.db_engine.begin() as conn:
        if values:
            await conn.execute(
                update(household_space).where(household_space.c.id == space_id).values(**values)
            )
            await conn.execute(
                audit_log.insert().values(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    actor=session["member_id"],
                    action=_SPACE_UPDATE_ACTION,
                    object_ref=str(space_id),
                    ts=datetime.now(UTC),
                )
            )
        row = (
            (await conn.execute(select(household_space).where(household_space.c.id == space_id)))
            .mappings()
            .one()
        )
    return SpaceResponse(**row)
