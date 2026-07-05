"""FKB entries / translations / consensus matrix (§7.2 "GET/POST/PATCH
/fkb/entries · POST /fkb/entries/{id}/publish", "GET/PATCH
/fkb/translations", "GET /consensus"). The consensus matrix is enum +
timestamp only — no aggregated or numeric evaluative field exists here
or anywhere it could be added by accident (G1/G3): ConsensusRow simply
has no such field to populate.
"""

import uuid
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select, update

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.domain.fkb_lifecycle import (
    EntryNotFoundError,
    propose_entry,
    publish_entry,
    retire_entry,
    revise_entry,
)
from api.repositories.fkb import FkbEntryRepository
from api.repositories.tables import consensus_state, fkb_entry, fkb_translation
from api.repositories.visibility import Viewer, ViewerContext

router = APIRouter(tags=["fkb"])

_VALID_LAYERS = frozenset(
    {"l1_fact", "l2_standard", "l3_communication_profile", "l4_consensus_history", "l5_improvement"}
)
_VALID_LEVELS = frozenset({"safety_redline", "hard_standard", "preference"})
_VALID_SOURCES = frozenset({"document_import", "communication_sediment", "manual_entry"})


class FkbEntryResponse(BaseModel):
    id: UUID
    space_id: UUID
    layer: str
    level: str
    canonical_text: str
    reason: str
    source: str
    version: int
    parent_id: UUID | None
    status: str


class FkbEntryProposeRequest(BaseModel):
    layer: str
    level: str
    canonical_text: str
    reason: str
    source: str


class FkbEntryPatchRequest(BaseModel):
    canonical_text: str | None = None
    reason: str | None = None
    level: str | None = None


class FkbEntryReviseRequest(BaseModel):
    canonical_text: str
    reason: str


def _owner_viewer(session: SessionData) -> ViewerContext:
    return ViewerContext(space_id=UUID(session["space_id"]), role=Viewer.OWNER)


@router.get("/fkb/entries", response_model=list[FkbEntryResponse])
async def list_entries(
    request: Request, session: SessionData = Depends(get_current_member)
) -> list[FkbEntryResponse]:
    repo = FkbEntryRepository(request.app.state.db_engine)
    rows = await repo.list_visible(_owner_viewer(session))
    return [FkbEntryResponse(**row) for row in rows]


@router.post("/fkb/entries", response_model=FkbEntryResponse, status_code=201)
async def create_entry(
    payload: FkbEntryProposeRequest,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> FkbEntryResponse:
    for field, value, allowed in (
        ("layer", payload.layer, _VALID_LAYERS),
        ("level", payload.level, _VALID_LEVELS),
        ("source", payload.source, _VALID_SOURCES),
    ):
        if value not in allowed:
            raise HTTPException(status_code=422, detail=f"invalid {field}: {value!r}")

    space_id = UUID(session["space_id"])
    entry_id = await propose_entry(
        request.app.state.db_engine,
        space_id=space_id,
        layer=payload.layer,
        level=payload.level,
        canonical_text=payload.canonical_text,
        reason=payload.reason,
        source=payload.source,
    )
    return await _fetch_entry(request, space_id, entry_id)


async def _fetch_entry(request: Request, space_id: UUID, entry_id: UUID) -> FkbEntryResponse:
    repo = FkbEntryRepository(request.app.state.db_engine)
    rows = await repo.list_visible(ViewerContext(space_id=space_id, role=Viewer.OWNER))
    for row in rows:
        if row["id"] == entry_id:
            return FkbEntryResponse(**row)
    raise HTTPException(status_code=404, detail="entry not found")


@router.patch("/fkb/entries/{entry_id}", response_model=FkbEntryResponse)
async def patch_entry(
    entry_id: UUID,
    payload: FkbEntryPatchRequest,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> FkbEntryResponse:
    space_id = UUID(session["space_id"])

    async with request.app.state.db_engine.begin() as conn:
        row = (
            (
                await conn.execute(
                    select(fkb_entry).where(
                        fkb_entry.c.id == entry_id, fkb_entry.c.space_id == space_id
                    )
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="entry not found")
        if row["status"] != "proposed":
            raise HTTPException(
                status_code=409,
                detail="only a proposed (unpublished) entry can be edited directly; "
                "use /revise for a published one",
            )

        values = payload.model_dump(exclude_none=True)
        if values:
            values["updated_at"] = datetime.now(UTC)
            await conn.execute(update(fkb_entry).where(fkb_entry.c.id == entry_id).values(**values))

    return await _fetch_entry(request, space_id, entry_id)


@router.post("/fkb/entries/{entry_id}/publish", response_model=FkbEntryResponse)
async def publish(
    entry_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> FkbEntryResponse:
    space_id = UUID(session["space_id"])
    try:
        await publish_entry(
            request.app.state.db_engine,
            request.app.state.arq_pool,
            space_id=space_id,
            entry_id=entry_id,
        )
    except EntryNotFoundError as exc:
        raise HTTPException(status_code=404, detail="entry not found") from exc
    return await _fetch_entry(request, space_id, entry_id)


@router.post("/fkb/entries/{entry_id}/revise", response_model=FkbEntryResponse, status_code=201)
async def revise(
    entry_id: UUID,
    payload: FkbEntryReviseRequest,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> FkbEntryResponse:
    space_id = UUID(session["space_id"])
    try:
        new_id = await revise_entry(
            request.app.state.db_engine,
            request.app.state.arq_pool,
            space_id=space_id,
            entry_id=entry_id,
            canonical_text=payload.canonical_text,
            reason=payload.reason,
        )
    except EntryNotFoundError as exc:
        raise HTTPException(status_code=404, detail="entry not found") from exc
    return await _fetch_entry(request, space_id, new_id)


@router.post("/fkb/entries/{entry_id}/retire", response_model=FkbEntryResponse)
async def retire(
    entry_id: UUID, request: Request, session: SessionData = Depends(get_current_member)
) -> FkbEntryResponse:
    space_id = UUID(session["space_id"])
    try:
        await retire_entry(request.app.state.db_engine, space_id=space_id, entry_id=entry_id)
    except EntryNotFoundError as exc:
        raise HTTPException(status_code=404, detail="entry not found") from exc
    return await _fetch_entry(request, space_id, entry_id)


# --- translations -----------------------------------------------------------


class FkbTranslationResponse(BaseModel):
    id: UUID
    entry_id: UUID
    lang: str
    text: str
    state: str
    frozen_by_event_id: UUID | None
    version: int


class FkbTranslationPatchRequest(BaseModel):
    entry_id: UUID
    lang: str
    text: str


@router.get("/fkb/translations", response_model=list[FkbTranslationResponse])
async def list_translations(
    request: Request,
    session: SessionData = Depends(get_current_member),
    entry_id: UUID | None = None,
) -> list[FkbTranslationResponse]:
    space_id = UUID(session["space_id"])
    stmt = select(fkb_translation).where(fkb_translation.c.space_id == space_id)
    if entry_id is not None:
        stmt = stmt.where(fkb_translation.c.entry_id == entry_id)
    async with request.app.state.db_engine.connect() as conn:
        rows = (await conn.execute(stmt)).mappings().all()
    return [FkbTranslationResponse(**row) for row in rows]


@router.patch("/fkb/translations", response_model=FkbTranslationResponse)
async def patch_translation(
    payload: FkbTranslationPatchRequest,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> FkbTranslationResponse:
    """A machine_draft translation is corrected in place; a frozen one is
    never mutated — human revision instead inserts a new machine_draft
    version on top, restarting confirmation, exactly like fkb_entry's own
    "修订=新版本" rule (§3.4/§5.7)."""
    space_id = UUID(session["space_id"])
    now = datetime.now(UTC)

    async with request.app.state.db_engine.begin() as conn:
        current = (
            (
                await conn.execute(
                    select(fkb_translation)
                    .where(
                        fkb_translation.c.space_id == space_id,
                        fkb_translation.c.entry_id == payload.entry_id,
                        fkb_translation.c.lang == payload.lang,
                    )
                    .order_by(fkb_translation.c.version.desc())
                )
            )
            .mappings()
            .first()
        )
        if current is None:
            raise HTTPException(status_code=404, detail="translation not found")

        if current["state"] != "frozen":
            await conn.execute(
                update(fkb_translation)
                .where(fkb_translation.c.id == current["id"])
                .values(text=payload.text, updated_at=now)
            )
            result_id = current["id"]
        else:
            result_id = uuid.uuid4()
            await conn.execute(
                fkb_translation.insert().values(
                    id=result_id,
                    entry_id=payload.entry_id,
                    space_id=space_id,
                    lang=payload.lang,
                    text=payload.text,
                    state="machine_draft",
                    frozen_by_event_id=None,
                    version=current["version"] + 1,
                    created_at=now,
                    updated_at=now,
                )
            )

        updated = (
            (await conn.execute(select(fkb_translation).where(fkb_translation.c.id == result_id)))
            .mappings()
            .one()
        )
    return FkbTranslationResponse(**updated)


# --- consensus matrix ---------------------------------------------------


class ConsensusRow(BaseModel):
    entry_id: UUID
    helper_member_id: UUID
    state: str
    confirmed_at: datetime | None
    method: str | None
    evidence_event_id: UUID | None


@router.get("/consensus", response_model=list[ConsensusRow])
async def get_consensus_matrix(
    request: Request,
    session: SessionData = Depends(get_current_member),
    entry: UUID | None = None,
    helper: UUID | None = None,
) -> list[ConsensusRow]:
    space_id = UUID(session["space_id"])
    stmt = select(consensus_state).where(consensus_state.c.space_id == space_id)
    if entry is not None:
        stmt = stmt.where(consensus_state.c.entry_id == entry)
    if helper is not None:
        stmt = stmt.where(consensus_state.c.helper_member_id == helper)

    async with request.app.state.db_engine.connect() as conn:
        rows = (await conn.execute(stmt)).mappings().all()
    return [ConsensusRow(**_consensus_fields(row)) for row in rows]


def _consensus_fields(row: Any) -> dict[str, Any]:
    return {
        "entry_id": row["entry_id"],
        "helper_member_id": row["helper_member_id"],
        "state": row["state"],
        "confirmed_at": row["confirmed_at"],
        "method": row["method"],
        "evidence_event_id": row["evidence_event_id"],
    }
