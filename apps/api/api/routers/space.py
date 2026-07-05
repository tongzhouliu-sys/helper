"""Space configuration (§7.2 "GET/PATCH /space"): language set and
canonical language, scoped to the authenticated member's own space —
a single-tenant console, no cross-space view exists here.
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select, update

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.repositories.tables import household_space

router = APIRouter(prefix="/space", tags=["space"])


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
        row = (
            (await conn.execute(select(household_space).where(household_space.c.id == space_id)))
            .mappings()
            .one()
        )
    return SpaceResponse(**row)
