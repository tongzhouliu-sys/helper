"""F5 onboarding pack management (§6-F5, product §3.6): open a plan for a
new episode, advance a day's slice, and read live progress. Plan creation
and day-push run in the worker (they slice FKB / dispatch confirmation
tasks); this router enqueues those jobs by name — the job-name strings
mirror worker.tasks.onboarding, duplicated across the api/worker boundary
rather than imported, same as fkb_import. Progress is read here directly
from consensus_state (product §3.6: the plan stores no fact copy).
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func, select

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.repositories.tables import consensus_state, employment_episode, onboarding_plan

router = APIRouter(prefix="/episodes", tags=["onboarding"])

#: worker.tasks.onboarding job names (duplicated across the boundary).
_CREATE_PLAN_JOB_NAME = "run_create_onboarding_plan"
_PUSH_DAY_JOB_NAME = "run_push_onboarding_day"


class AdvanceRequest(BaseModel):
    day_offset: int


class OnboardingProgressResponse(BaseModel):
    episode_id: UUID
    plan_id: UUID | None
    slices: list[dict[str, Any]]
    progress: dict[str, int]


async def _require_episode(request: Request, space_id: UUID, episode_id: UUID) -> None:
    async with request.app.state.db_engine.connect() as conn:
        row = (
            await conn.execute(
                select(employment_episode.c.id).where(
                    employment_episode.c.id == episode_id,
                    employment_episode.c.space_id == space_id,
                )
            )
        ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="episode not found")


@router.post("/{episode_id}/onboarding", status_code=202)
async def start_onboarding(
    episode_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> dict[str, str]:
    space_id = UUID(session["space_id"])
    await _require_episode(request, space_id, episode_id)
    await request.app.state.arq_pool.enqueue_job(
        _CREATE_PLAN_JOB_NAME, space_id=str(space_id), episode_id=str(episode_id)
    )
    return {"status": "scheduled"}


@router.post("/{episode_id}/onboarding/advance", status_code=202)
async def advance_onboarding(
    episode_id: UUID,
    payload: AdvanceRequest,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> dict[str, str]:
    space_id = UUID(session["space_id"])
    await _require_episode(request, space_id, episode_id)
    async with request.app.state.db_engine.connect() as conn:
        plan = (
            await conn.execute(
                select(onboarding_plan.c.id).where(onboarding_plan.c.episode_id == episode_id)
            )
        ).first()
    if plan is None:
        raise HTTPException(status_code=404, detail="no onboarding plan for this episode")
    await request.app.state.arq_pool.enqueue_job(
        _PUSH_DAY_JOB_NAME, plan_id=str(plan.id), day_offset=payload.day_offset
    )
    return {"status": "scheduled"}


@router.get("/{episode_id}/onboarding", response_model=OnboardingProgressResponse)
async def get_onboarding(
    episode_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> OnboardingProgressResponse:
    space_id = UUID(session["space_id"])
    await _require_episode(request, space_id, episode_id)
    async with request.app.state.db_engine.connect() as conn:
        plan = (
            (
                await conn.execute(
                    select(onboarding_plan).where(onboarding_plan.c.episode_id == episode_id)
                )
            )
            .mappings()
            .first()
        )
        progress_rows = (
            await conn.execute(
                select(consensus_state.c.state, func.count())
                .where(consensus_state.c.episode_id == episode_id)
                .group_by(consensus_state.c.state)
            )
        ).all()

    progress = {state: count for state, count in progress_rows}
    return OnboardingProgressResponse(
        episode_id=episode_id,
        plan_id=plan["id"] if plan else None,
        slices=list(plan["slices"]) if plan else [],
        progress=progress,
    )
