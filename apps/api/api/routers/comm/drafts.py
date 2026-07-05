"""Draft Web entry + confirm gate (V1.1 §4, P13/P15). The draft domain is
channel-agnostic (draft:{member_id}:{id}, E2-T03), so a draft started on
WhatsApp is visible and confirmable here and vice-versa. The confirm path is
symmetric with the WhatsApp send button and shares the *same* gate (G6):
`POST /comm/drafts/{id}/confirm` is the only Web place a ConfirmationToken is
issued, after which deliver() runs exactly as for WhatsApp. Cancel is a hard
Redis DEL (G4). All mutations are CSRF-protected.

Generation / ASR / regeneration run in the worker; this router enqueues
those jobs by name and returns immediately — the result arrives over SSE
(draft.updated / draft.transcript_ready). Registering those worker job
functions is later work, the same api→worker handoff pattern as every other
enqueue in this codebase (e.g. deliver, regenerate_draft).
"""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from schemas.comm import (
    DraftCreateRequest,
    DraftPatchRequest,
    TaskConfirmRequest,
    TranscriptConfirmRequest,
)
from schemas.tokens import ConfirmationToken

from api.auth.csrf import require_csrf
from api.auth.dependencies import get_current_web_member
from api.auth.session import SessionData
from api.channel.callback import CONFIRMATION_TOKEN_WINDOW_SECONDS, _write_audit_log
from api.routers.comm.media import MediaPresigner, MediaRefError
from api.state.drafts import DraftStore
from api.state.session import (
    DraftConflict,
    SessionStateMachine,
    cancel_draft,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/comm/drafts", tags=["comm-drafts"])

GENERATE_WEB_DRAFT_JOB = "generate_web_draft"
TRANSCRIBE_WEB_VOICE_JOB = "transcribe_web_voice"
REGENERATE_WEB_DRAFT_JOB = "regenerate_web_draft"


class DraftAck(BaseModel):
    draft_id: str
    status: str


class ConfirmAck(BaseModel):
    draft_id: str
    status: str = "send_enqueued"


class CurrentDraftResponse(BaseModel):
    draft_id: str
    source_text: str | None = None
    target_text: str | None = None
    event_type: str | None = None
    level: str | None = None
    referenced_entries: list[str] = []


def _draft_store(request: Request) -> DraftStore:
    return DraftStore(request.app.state.redis_draft)


def _session(request: Request) -> SessionStateMachine:
    return SessionStateMachine(request.app.state.redis_main)


def _view(draft_id: str, payload: dict | None) -> CurrentDraftResponse:  # type: ignore[type-arg]
    draft = (payload or {}).get("draft", {})
    return CurrentDraftResponse(
        draft_id=draft_id,
        source_text=draft.get("source_text"),
        target_text=draft.get("target_text"),
        event_type=draft.get("event_type"),
        level=draft.get("level"),
        referenced_entries=draft.get("referenced_entries", []),
    )


@router.post("", response_model=DraftAck, status_code=202, dependencies=[Depends(require_csrf)])
async def create_draft(
    payload: DraftCreateRequest,
    request: Request,
    member: SessionData = Depends(get_current_web_member),
) -> DraftAck:
    member_id = member["member_id"]
    draft_store = _draft_store(request)
    session = _session(request)

    media_key: str | None = None
    if payload.media_ref is not None:
        try:
            claims = MediaPresigner(request.app.state.settings.confirmation_token_secret).verify(
                payload.media_ref
            )
        except MediaRefError as exc:
            raise HTTPException(status_code=400, detail="invalid or expired media_ref") from exc
        if claims.member_id != member_id:
            raise HTTPException(status_code=403, detail="media_ref belongs to another member")
        media_key = claims.key

    draft_id = str(uuid.uuid4())
    try:
        await session.begin_draft(member_id, draft_id)
    except DraftConflict as exc:
        existing_id = exc.snapshot.draft_id
        current = await draft_store.get(member_id, existing_id) if existing_id else None
        raise HTTPException(
            status_code=409,
            detail={
                "reason": "draft_pending",
                "draft_id": existing_id,
                "current_draft": _view(existing_id or "", current).model_dump(),
            },
        ) from exc

    if media_key is not None:
        await request.app.state.arq_pool.enqueue_job(
            TRANSCRIBE_WEB_VOICE_JOB, member_id=member_id, draft_id=draft_id, media_key=media_key
        )
        return DraftAck(draft_id=draft_id, status="transcribing")

    await request.app.state.arq_pool.enqueue_job(
        GENERATE_WEB_DRAFT_JOB,
        member_id=member_id,
        draft_id=draft_id,
        source_text=payload.text,
        event_type=payload.event_type.value if payload.event_type else None,
    )
    return DraftAck(draft_id=draft_id, status="generating")


@router.get("/current", response_model=CurrentDraftResponse)
async def current_draft(
    request: Request, member: SessionData = Depends(get_current_web_member)
) -> CurrentDraftResponse:
    member_id = member["member_id"]
    snapshot = await _session(request).get_state(member_id)
    if snapshot.draft_id is None:
        raise HTTPException(status_code=404, detail="no current draft")
    payload = await _draft_store(request).get(member_id, snapshot.draft_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="no current draft")
    return _view(snapshot.draft_id, payload)


@router.post(
    "/{draft_id}/transcript-confirm",
    response_model=DraftAck,
    dependencies=[Depends(require_csrf)],
)
async def transcript_confirm(
    draft_id: str,
    payload: TranscriptConfirmRequest,
    request: Request,
    member: SessionData = Depends(get_current_web_member),
) -> DraftAck:
    await _require_own_draft(request, member["member_id"], draft_id, allow_missing_content=True)
    await request.app.state.arq_pool.enqueue_job(
        GENERATE_WEB_DRAFT_JOB,
        member_id=member["member_id"],
        draft_id=draft_id,
        source_text=payload.text,
        event_type=None,
    )
    return DraftAck(draft_id=draft_id, status="generating")


@router.patch("/{draft_id}", response_model=DraftAck, dependencies=[Depends(require_csrf)])
async def patch_draft(
    draft_id: str,
    payload: DraftPatchRequest,
    request: Request,
    member: SessionData = Depends(get_current_web_member),
) -> DraftAck:
    await _require_own_draft(request, member["member_id"], draft_id)
    await request.app.state.arq_pool.enqueue_job(
        REGENERATE_WEB_DRAFT_JOB,
        member_id=member["member_id"],
        draft_id=draft_id,
        additional_input=payload.additional_input,
    )
    return DraftAck(draft_id=draft_id, status="regenerating")


@router.post("/{draft_id}/confirm", response_model=ConfirmAck, dependencies=[Depends(require_csrf)])
async def confirm_draft(
    draft_id: str,
    payload: TaskConfirmRequest,
    request: Request,
    member: SessionData = Depends(get_current_web_member),
) -> ConfirmAck:
    """The Web send gate (G6): issue a ConfirmationToken and enqueue deliver —
    the same two actions the WhatsApp send button performs, no second path."""
    member_id = member["member_id"]
    await _require_own_draft(request, member_id, draft_id)

    token = ConfirmationToken(request.app.state.settings.confirmation_token_secret).issue(
        draft_id, member_id, CONFIRMATION_TOKEN_WINDOW_SECONDS
    )
    await request.app.state.arq_pool.enqueue_job(
        "deliver", draft_id=draft_id, member_id=member_id, confirmation_token=token
    )
    await _write_audit_log(
        request.app.state.db_engine,
        space_id=uuid.UUID(member["space_id"]),
        actor=member_id,
        action="confirmation_token_issued",
        object_ref=draft_id,
    )
    logger.info("web draft send enqueued: member_id=%s draft_id=%s", member_id, draft_id)
    return ConfirmAck(draft_id=draft_id)


@router.delete("/{draft_id}", status_code=204, dependencies=[Depends(require_csrf)])
async def delete_draft(
    draft_id: str,
    request: Request,
    member: SessionData = Depends(get_current_web_member),
) -> Response:
    """G4 Web variant: hard DEL of the draft + return the session to IDLE —
    nothing left to read afterward."""
    await cancel_draft(_draft_store(request), _session(request), member["member_id"], draft_id)
    return Response(status_code=204)


async def _require_own_draft(
    request: Request, member_id: str, draft_id: str, *, allow_missing_content: bool = False
) -> None:
    """The draft must be this member's current DRAFT_PENDING draft. When
    allow_missing_content is set (transcript-confirm, before generation), the
    draft-store payload need not exist yet — only the session binding."""
    snapshot = await _session(request).get_state(member_id)
    if snapshot.draft_id != draft_id:
        raise HTTPException(status_code=404, detail="no such draft for this member")
    if allow_missing_content:
        return
    if not await _draft_store(request).exists(member_id, draft_id):
        raise HTTPException(status_code=404, detail="no such draft for this member")
