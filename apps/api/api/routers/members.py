"""Member roster and binding (§7.2 "GET/POST /members · POST
/members/{id}/bind"). Binding here is the *manual* console counterpart
to the same invited -> active transition a member's own first WhatsApp
message drives automatically (worker.handlers.binding, E1-T09) — both
write the same consent audit_log action, just triggered a different way.
"""

import uuid
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from schemas.enums import MemberStatus
from sqlalchemy import select, update

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.repositories.tables import audit_log, member

router = APIRouter(prefix="/members", tags=["members"])

#: worker.handlers.binding.CONSENT_ACTION — duplicated rather than
#: imported since api and worker never import each other's internals.
CONSENT_ACTION = "member_bound_consent_recorded"

_VALID_ROLES = frozenset({"owner", "helper", "agency_contact"})


class MemberCreateRequest(BaseModel):
    role: str
    preferred_language: str
    wa_id: str


class MemberResponse(BaseModel):
    id: UUID
    space_id: UUID
    role: str
    preferred_language: str
    wa_id: str
    status: str


@router.get("", response_model=list[MemberResponse])
async def list_members(
    request: Request, session: SessionData = Depends(get_current_member)
) -> list[MemberResponse]:
    space_id = UUID(session["space_id"])
    async with request.app.state.db_engine.connect() as conn:
        rows = (
            (await conn.execute(select(member).where(member.c.space_id == space_id)))
            .mappings()
            .all()
        )
    return [MemberResponse(**row) for row in rows]


@router.post("", response_model=MemberResponse, status_code=201)
async def create_member(
    payload: MemberCreateRequest,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> MemberResponse:
    if payload.role not in _VALID_ROLES:
        raise HTTPException(status_code=422, detail=f"invalid role: {payload.role!r}")

    space_id = UUID(session["space_id"])
    new_id = uuid.uuid4()
    now = datetime.now(UTC)
    async with request.app.state.db_engine.begin() as conn:
        await conn.execute(
            member.insert().values(
                id=new_id,
                space_id=space_id,
                role=payload.role,
                preferred_language=payload.preferred_language,
                wa_id=payload.wa_id,
                status=MemberStatus.INVITED.value,
                created_at=now,
                updated_at=now,
            )
        )
        row = (await conn.execute(select(member).where(member.c.id == new_id))).mappings().one()
    return MemberResponse(**row)


@router.post("/{member_id}/bind", response_model=MemberResponse)
async def bind_member(
    member_id: UUID,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> MemberResponse:
    space_id = UUID(session["space_id"])
    now = datetime.now(UTC)
    async with request.app.state.db_engine.begin() as conn:
        existing = (
            (
                await conn.execute(
                    select(member).where(member.c.id == member_id, member.c.space_id == space_id)
                )
            )
            .mappings()
            .first()
        )
        if existing is None:
            raise HTTPException(status_code=404, detail="member not found")

        await conn.execute(
            update(member)
            .where(member.c.id == member_id)
            .values(status=MemberStatus.ACTIVE.value, updated_at=now)
        )
        await conn.execute(
            audit_log.insert().values(
                id=uuid.uuid4(),
                space_id=space_id,
                actor=session["member_id"],
                action=CONSENT_ACTION,
                object_ref=str(member_id),
                ts=now,
            )
        )
        updated = (
            (await conn.execute(select(member).where(member.c.id == member_id))).mappings().one()
        )
    return MemberResponse(**updated)
