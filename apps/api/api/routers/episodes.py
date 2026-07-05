"""Employment episode open/archive (§7.2 "POST /episodes · POST
/episodes/{id}/archive"). Archiving only flips this row's own status;
the write-rejection on *other* tables once archived (G4) is already
enforced at the trigger level (E1-T04) — this endpoint doesn't
duplicate that guard, it just performs the one transition that arms it.
"""

import uuid
from datetime import UTC, date, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from schemas.enums import EpisodeStatus
from sqlalchemy import select, update

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.repositories.tables import employment_episode

router = APIRouter(prefix="/episodes", tags=["episodes"])


class EpisodeCreateRequest(BaseModel):
    helper_member_id: UUID
    start_date: date


class EpisodeResponse(BaseModel):
    id: UUID
    space_id: UUID
    helper_member_id: UUID
    start_date: date
    end_date: date | None
    status: str


@router.post("", response_model=EpisodeResponse, status_code=201)
async def create_episode(
    payload: EpisodeCreateRequest,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> EpisodeResponse:
    space_id = UUID(session["space_id"])
    new_id = uuid.uuid4()
    now = datetime.now(UTC)
    async with request.app.state.db_engine.begin() as conn:
        await conn.execute(
            employment_episode.insert().values(
                id=new_id,
                space_id=space_id,
                helper_member_id=payload.helper_member_id,
                start_date=payload.start_date,
                status=EpisodeStatus.ACTIVE.value,
                created_at=now,
                updated_at=now,
            )
        )
        row = (
            (
                await conn.execute(
                    select(employment_episode).where(employment_episode.c.id == new_id)
                )
            )
            .mappings()
            .one()
        )
    return EpisodeResponse(**row)


@router.post("/{episode_id}/archive", response_model=EpisodeResponse)
async def archive_episode(
    episode_id: UUID,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> EpisodeResponse:
    space_id = UUID(session["space_id"])
    now = datetime.now(UTC)
    async with request.app.state.db_engine.begin() as conn:
        existing = (
            (
                await conn.execute(
                    select(employment_episode).where(
                        employment_episode.c.id == episode_id,
                        employment_episode.c.space_id == space_id,
                    )
                )
            )
            .mappings()
            .first()
        )
        if existing is None:
            raise HTTPException(status_code=404, detail="episode not found")

        await conn.execute(
            update(employment_episode)
            .where(employment_episode.c.id == episode_id)
            .values(status=EpisodeStatus.ARCHIVED.value, end_date=date.today(), updated_at=now)
        )
        updated = (
            (
                await conn.execute(
                    select(employment_episode).where(employment_episode.c.id == episode_id)
                )
            )
            .mappings()
            .one()
        )
    return EpisodeResponse(**updated)
