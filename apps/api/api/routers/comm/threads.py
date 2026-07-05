"""Thread timeline, confirmation-task response, read receipts, and the
sediment-proposal Web response (V1.1 §4). Visibility is enforced by the
existing predicate layer (E1-T06) — this router never hand-writes a filter.
owner/helper reach comm; agency has no Web identity and is refused (403).
Task response is idempotent across channels: once resolved, a second answer
(here or on WhatsApp) reports "already completed".
"""

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select, text

from api.auth.csrf import require_csrf
from api.auth.dependencies import get_current_web_member
from api.auth.session import SessionData
from api.channel.confirmation_callback import (
    NoActiveConfirmationTaskError,
    handle_confirmation_response,
)
from api.repositories.events import EventRepository
from api.repositories.tables import member as member_table
from api.repositories.visibility import Viewer, ViewerContext

router = APIRouter(prefix="/comm", tags=["comm-threads"])

CANCEL_ESCALATION_JOB = "cancel_unread_escalation"
RESPOND_SEDIMENT_JOB = "respond_sediment_proposal"


class ThreadSummary(BaseModel):
    thread_id: str
    last_event_id: str
    last_event_type: str
    last_event_at: datetime | None
    state: str


class EventView(BaseModel):
    id: str
    thread_id: str
    event_type: str
    level: str | None
    state: str
    initiator_id: str
    delivered_at: datetime | None
    related_entries: list[str]


class TaskView(BaseModel):
    id: str
    strength: str
    payload: dict[str, Any]
    entry_id: str | None
    event_id: str | None


class TaskRespondRequest(BaseModel):
    response_id: str


class ProposalRespondRequest(BaseModel):
    decision: Literal["accept", "revise", "ignore"]


async def _viewer(request: Request, member: SessionData) -> ViewerContext:
    space_id = uuid.UUID(member["space_id"])
    member_id = uuid.UUID(member["member_id"])
    async with request.app.state.db_engine.connect() as conn:
        row = (
            await conn.execute(select(member_table.c.role).where(member_table.c.id == member_id))
        ).first()
    role = row[0] if row is not None else None
    if role == "owner":
        return ViewerContext(space_id=space_id, role=Viewer.OWNER)
    if role == "helper":
        return ViewerContext(space_id=space_id, role=Viewer.HELPER, member_id=member_id)
    raise HTTPException(status_code=403, detail="no comm access for this role")


@router.get("/threads", response_model=list[ThreadSummary])
async def list_threads(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> list[ThreadSummary]:
    viewer = await _viewer(request, member)
    events = await EventRepository(request.app.state.db_engine).list_visible(viewer)

    latest: dict[str, Any] = {}
    for row in events:
        tid = str(row["thread_id"])
        current = latest.get(tid)
        if current is None or _event_sort_key(row) > _event_sort_key(current):
            latest[tid] = row
    summaries = [
        ThreadSummary(
            thread_id=str(row["thread_id"]),
            last_event_id=str(row["id"]),
            last_event_type=row["event_type"],
            last_event_at=row["delivered_at"],
            state=row["state"],
        )
        for row in latest.values()
    ]
    summaries.sort(key=lambda s: (s.last_event_at is not None, s.last_event_at), reverse=True)
    return summaries


@router.get("/threads/{thread_id}/events", response_model=list[EventView])
async def list_thread_events(
    thread_id: str, request: Request, member: SessionData = Depends(get_current_web_member)
) -> list[EventView]:
    viewer = await _viewer(request, member)
    events = await EventRepository(request.app.state.db_engine).list_visible(viewer)
    in_thread = [row for row in events if str(row["thread_id"]) == thread_id]
    in_thread.sort(key=_event_sort_key)
    return [
        EventView(
            id=str(row["id"]),
            thread_id=str(row["thread_id"]),
            event_type=row["event_type"],
            level=row["level"],
            state=row["state"],
            initiator_id=str(row["initiator_id"]),
            delivered_at=row["delivered_at"],
            related_entries=[str(e) for e in row["related_entries"]],
        )
        for row in in_thread
    ]


@router.post("/events/{event_id}/read", dependencies=[Depends(require_csrf)])
async def mark_event_read(
    event_id: str, request: Request, member: SessionData = Depends(get_current_web_member)
) -> dict[str, str]:
    viewer = await _viewer(request, member)  # 403s agency; scopes to space
    now = datetime.now(UTC)
    async with request.app.state.db_engine.begin() as conn:
        updated = await conn.execute(
            text(
                "UPDATE message_delivery SET read_at = :now, updated_at = :now "
                "WHERE event_id = :event_id AND channel = 'web' AND space_id = :space_id"
            ),
            {"now": now, "event_id": uuid.UUID(event_id), "space_id": viewer.space_id},
        )
    # Expose the escalation-cancel hook: any-channel read cancels the pending
    # WhatsApp补达 (E7-T10 registers/consumes this).
    await request.app.state.arq_pool.enqueue_job(
        CANCEL_ESCALATION_JOB, event_id=event_id, member_id=member["member_id"]
    )
    return {"status": "read" if updated.rowcount else "no_web_delivery"}


@router.get("/tasks", response_model=list[TaskView])
async def list_tasks(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> list[TaskView]:
    member_id = uuid.UUID(member["member_id"])
    async with request.app.state.db_engine.connect() as conn:
        rows = (
            (
                await conn.execute(
                    text(
                        "SELECT id, strength, payload, entry_id, event_id FROM confirmation_task "
                        "WHERE member_id = :member_id AND state = 'pending' "
                        "ORDER BY created_at DESC"
                    ),
                    {"member_id": member_id},
                )
            )
            .mappings()
            .all()
        )
    return [
        TaskView(
            id=str(row["id"]),
            strength=row["strength"],
            payload=row["payload"],
            entry_id=str(row["entry_id"]) if row["entry_id"] else None,
            event_id=str(row["event_id"]) if row["event_id"] else None,
        )
        for row in rows
    ]


@router.post("/tasks/{task_id}/respond", dependencies=[Depends(require_csrf)])
async def respond_task(
    task_id: str,
    payload: TaskRespondRequest,
    request: Request,
    member: SessionData = Depends(get_current_web_member),
) -> dict[str, Any]:
    member_id = member["member_id"]
    engine = request.app.state.db_engine
    async with engine.connect() as conn:
        row = (
            (
                await conn.execute(
                    text(
                        "SELECT state FROM confirmation_task "
                        "WHERE id = :id AND member_id = :member_id"
                    ),
                    {"id": uuid.UUID(task_id), "member_id": uuid.UUID(member_id)},
                )
            )
            .mappings()
            .first()
        )
    if row is None:
        raise HTTPException(status_code=404, detail="no such task for this member")
    if row["state"] != "pending":
        # Idempotent: already answered here or on the other channel.
        return {"status": "already_completed"}

    try:
        result = await handle_confirmation_response(
            member_id=member_id, response_id=payload.response_id, db_engine=engine
        )
    except NoActiveConfirmationTaskError:
        return {"status": "already_completed"}
    return {"status": "completed" if result["understood"] else "needs_followup", **result}


@router.post(
    "/proposals/{proposal_id}/respond", status_code=202, dependencies=[Depends(require_csrf)]
)
async def respond_proposal(
    proposal_id: str,
    payload: ProposalRespondRequest,
    request: Request,
    member: SessionData = Depends(get_current_web_member),
) -> dict[str, str]:
    """Web form of the T4 sediment-proposal buttons (入库 / 修改 / 忽略),
    reusing the E4-T05 flow — accept republishes through the FKB publish
    path. The worker performs the decided action."""
    await request.app.state.arq_pool.enqueue_job(
        RESPOND_SEDIMENT_JOB,
        proposal_id=proposal_id,
        member_id=member["member_id"],
        decision=payload.decision,
    )
    return {"status": "accepted", "decision": payload.decision}


def _event_sort_key(row: Any) -> tuple[bool, datetime]:
    delivered = row["delivered_at"]
    return (delivered is not None, delivered or datetime.min.replace(tzinfo=UTC))
