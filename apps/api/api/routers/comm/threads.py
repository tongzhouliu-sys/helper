"""Thread timeline, confirmation-task response, read receipts, and the
sediment-proposal Web response (V1.1 §4). Visibility is enforced by the
existing predicate layer (E1-T06) — this router never hand-writes a filter.
owner/helper reach comm; agency has no Web identity and is refused (403).
Task response is idempotent across channels: once resolved, a second answer
(here or on WhatsApp) reports "already completed".
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from schemas.enums import EpisodeStatus
from sqlalchemy import select, text

from api.auth.csrf import require_csrf
from api.auth.dependencies import get_current_web_member
from api.auth.session import SessionData
from api.channel.confirmation_callback import (
    NoActiveConfirmationTaskError,
    handle_confirmation_response,
)
from api.repositories.consensus import ConsensusStateRepository
from api.repositories.events import EventRepository
from api.repositories.fkb import FkbEntryRepository
from api.repositories.tables import employment_episode, event_content
from api.repositories.tables import member as member_table
from api.repositories.visibility import Viewer, ViewerContext
from api.state.sediment import SedimentProposalReader

router = APIRouter(prefix="/comm", tags=["comm-threads"])

CANCEL_ESCALATION_JOB = "cancel_unread_escalation"
RESPOND_SEDIMENT_JOB = "respond_sediment_proposal"


class ThreadSummary(BaseModel):
    thread_id: str
    last_event_id: str
    last_event_type: str
    last_event_at: datetime | None
    state: str
    last_event_preview: str | None = None


class EventView(BaseModel):
    id: str
    thread_id: str
    event_type: str
    level: str | None
    state: str
    initiator_id: str
    delivered_at: datetime | None
    related_entries: list[str]
    source_lang: str | None = None
    source_text: str | None = None
    display_text: str | None = None
    display_lang: str | None = None
    back_translation: str | None = None
    media_refs: list[str] = []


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


class ProposalView(BaseModel):
    proposal_id: str
    canonical_text: str
    reason: str
    level: str
    layer: str
    event_id: str


class EntryDetailView(BaseModel):
    id: str
    canonical_text: str
    reason: str
    level: str
    consensus_state: str | None = None
    confirmed_at: datetime | None = None


async def _viewer(request: Request, member: SessionData) -> tuple[ViewerContext, str | None]:
    space_id = uuid.UUID(member["space_id"])
    member_id = uuid.UUID(member["member_id"])
    async with request.app.state.db_engine.connect() as conn:
        row = (
            await conn.execute(
                select(member_table.c.role, member_table.c.preferred_language).where(
                    member_table.c.id == member_id
                )
            )
        ).first()
    if row is None:
        raise HTTPException(status_code=403, detail="no comm access for this role")
    role, preferred_language = row[0], row[1]
    if role == "owner":
        return ViewerContext(space_id=space_id, role=Viewer.OWNER), preferred_language
    if role == "helper":
        return (
            ViewerContext(space_id=space_id, role=Viewer.HELPER, member_id=member_id),
            preferred_language,
        )
    raise HTTPException(status_code=403, detail="no comm access for this role")


async def _event_contents(
    request: Request, viewer: ViewerContext, event_ids: list[uuid.UUID]
) -> dict[str, dict[str, Any]]:
    """event_content rows keyed by event_id for the given (already-visible)
    events. Read via SQL only after EventRepository's visibility predicate
    has already narrowed the set — this helper never filters visibility."""
    if not event_ids:
        return {}
    async with request.app.state.db_engine.connect() as conn:
        rows = (
            (
                await conn.execute(
                    select(
                        event_content.c.event_id,
                        event_content.c.source_lang,
                        event_content.c.source_text,
                        event_content.c.translations,
                        event_content.c.media_refs,
                    ).where(event_content.c.event_id.in_(event_ids))
                )
            )
            .mappings()
            .all()
        )
    return {str(row["event_id"]): dict(row) for row in rows}


def _display_for(
    content: dict[str, Any] | None, preferred_language: str | None
) -> tuple[str | None, str | None, str | None, list[str]]:
    """Resolve the per-viewer display text from an event_content row. Falls
    back to source_text when the viewer's language has no translation."""
    if content is None:
        return None, None, None, []
    source_text = content.get("source_text")
    translations = content.get("translations") or {}
    display_text = source_text
    display_lang = content.get("source_lang")
    if preferred_language and preferred_language in translations:
        display_text = translations[preferred_language]
        display_lang = preferred_language
    back_translation = translations.get("back_translation")
    media_refs = [str(m) for m in (content.get("media_refs") or [])]
    return display_text, display_lang, back_translation, media_refs


@router.get("/threads", response_model=list[ThreadSummary])
async def list_threads(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> list[ThreadSummary]:
    viewer, preferred_language = await _viewer(request, member)
    events = await EventRepository(request.app.state.db_engine).list_visible(viewer)

    latest: dict[str, Any] = {}
    for row in events:
        tid = str(row["thread_id"])
        current = latest.get(tid)
        if current is None or _event_sort_key(row) > _event_sort_key(current):
            latest[tid] = row
    event_ids = [row["id"] for row in latest.values()]
    contents = await _event_contents(request, viewer, event_ids)
    summaries = [
        ThreadSummary(
            thread_id=str(row["thread_id"]),
            last_event_id=str(row["id"]),
            last_event_type=row["event_type"],
            last_event_at=row["delivered_at"],
            state=row["state"],
            last_event_preview=_preview(contents.get(str(row["id"]), {}), preferred_language),
        )
        for row in latest.values()
    ]
    summaries.sort(key=lambda s: (s.last_event_at is not None, s.last_event_at), reverse=True)
    return summaries


@router.get("/threads/{thread_id}/events", response_model=list[EventView])
async def list_thread_events(
    thread_id: str, request: Request, member: SessionData = Depends(get_current_web_member)
) -> list[EventView]:
    viewer, preferred_language = await _viewer(request, member)
    events = await EventRepository(request.app.state.db_engine).list_visible(viewer)
    in_thread = [row for row in events if str(row["thread_id"]) == thread_id]
    in_thread.sort(key=_event_sort_key)
    contents = await _event_contents(request, viewer, [row["id"] for row in in_thread])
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
            source_lang=(content := contents.get(str(row["id"]), {})).get("source_lang"),
            source_text=content.get("source_text"),
            display_text=_display_for(content, preferred_language)[0],
            display_lang=_display_for(content, preferred_language)[1],
            back_translation=_display_for(content, preferred_language)[2],
            media_refs=_display_for(content, preferred_language)[3],
        )
        for row in in_thread
    ]


@router.post("/events/{event_id}/read", dependencies=[Depends(require_csrf)])
async def mark_event_read(
    event_id: str, request: Request, member: SessionData = Depends(get_current_web_member)
) -> dict[str, str]:
    viewer, _ = await _viewer(request, member)  # 403s agency; scopes to space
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


@router.get("/proposals/current", response_model=ProposalView | None)
async def current_proposal(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> ProposalView | None:
    """The owner's current sediment proposal (V1.1 §6.2 todo, "一次一条").
    Read-only over the redis-main keyspace the worker writes. None when no
    proposal is outstanding. Helper/agency have no proposal todo."""
    member_id = uuid.UUID(member["member_id"])
    async with request.app.state.db_engine.connect() as conn:
        role = (
            (
                await conn.execute(
                    select(member_table.c.role).where(member_table.c.id == member_id)
                )
            ).first()
        )[0]
    if role != "owner":
        raise HTTPException(status_code=403, detail="sediment proposals are owner-only")
    found = await SedimentProposalReader(request.app.state.redis_main).get_current(member_id)
    if found is None:
        return None
    proposal_id, payload = found
    return ProposalView(
        proposal_id=proposal_id,
        canonical_text=payload["canonical_text"],
        reason=payload["reason"],
        level=payload["level"],
        layer=payload["layer"],
        event_id=payload["event_id"],
    )


@router.get("/entries", response_model=list[EntryDetailView])
async def list_entry_details(
    request: Request,
    member: SessionData = Depends(get_current_web_member),
    ids: list[uuid.UUID] = Query(default_factory=list),
) -> list[EntryDetailView]:
    """Referenced-entry chips for the draft-review panel (V1.1 §6.2). Web
    session reads entry canonical text / reason / level plus the *counterpart's*
    consensus state: for the owner that's the space's active helper; for a
    helper it's their own state (the owner has no consensus_state). Visibility
    is enforced by the predicate layer — ids outside the viewer's domain are
    silently dropped, never surfaced as 404."""
    viewer, _ = await _viewer(request, member)
    repo = FkbEntryRepository(request.app.state.db_engine)
    entries = await repo.list_visible(viewer)
    wanted = {uid for uid in ids}
    by_id = {row["id"]: row for row in entries if row["id"] in wanted}

    consensus_rows: Sequence[Any] = []
    if by_id:
        consensus_repo = ConsensusStateRepository(request.app.state.db_engine)
        consensus_rows = await consensus_repo.list_visible(viewer)

    # Resolve the counterpart helper for the owner: the active episode's helper.
    if viewer.role is Viewer.OWNER and by_id:
        async with request.app.state.db_engine.connect() as conn:
            ep_rows = (
                await conn.execute(
                    select(employment_episode.c.helper_member_id).where(
                        employment_episode.c.space_id == viewer.space_id,
                        employment_episode.c.status == EpisodeStatus.ACTIVE.value,
                    )
                )
            ).all()
        active_helpers = {row[0] for row in ep_rows}
    else:
        active_helpers = set()

    result: list[EntryDetailView] = []
    for entry_id in ids:
        row = by_id.get(entry_id)
        if row is None:
            continue  # outside the viewer's domain — silently filtered
        consensus_state_val: str | None = None
        confirmed_at: datetime | None = None
        for crow in consensus_rows:
            if crow["entry_id"] != entry_id:
                continue
            if viewer.role is Viewer.HELPER:
                # helper sees their own state (already scoped by the repo).
                consensus_state_val = crow["state"]
                confirmed_at = crow["confirmed_at"]
                break
            # owner sees the active helper's state.
            if crow["helper_member_id"] in active_helpers:
                consensus_state_val = crow["state"]
                confirmed_at = crow["confirmed_at"]
                break
        result.append(
            EntryDetailView(
                id=str(row["id"]),
                canonical_text=row["canonical_text"],
                reason=row["reason"],
                level=row["level"],
                consensus_state=consensus_state_val,
                confirmed_at=confirmed_at,
            )
        )
    return result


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


def _preview(content: dict[str, Any], preferred_language: str | None) -> str | None:
    """A short preview of the last event's display text for the thread list.
    Truncated server-side; never a count (G1)."""
    display_text, _, _, _ = _display_for(content, preferred_language)
    if not display_text:
        return None
    return display_text[:120]
