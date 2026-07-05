"""wa_id -> member routing lookup (§4.5: "wa_id 全局唯一（P4 路由键）").

This is deliberately outside the BaseRepository/visibility-predicate system
(api/repositories/): those predicates answer "what can this already-
identified viewer see inside their space", whereas this answers "which
space does this inbound phone number even belong to" — a lookup that by
definition precedes knowing a space_id, so there is no tenant to scope it
by yet. It is the one place allowed to query `member` by wa_id alone.
"""

from uuid import UUID

from sqlalchemy import RowMapping, select
from sqlalchemy.ext.asyncio import AsyncEngine

from api.repositories.tables import member


async def find_member_by_wa_id(engine: AsyncEngine, wa_id: str) -> RowMapping | None:
    stmt = select(member).where(member.c.wa_id == wa_id)
    async with engine.connect() as conn:
        result = await conn.execute(stmt)
        return result.mappings().first()


async def find_space_id_by_wa_id(engine: AsyncEngine, wa_id: str) -> UUID | None:
    row = await find_member_by_wa_id(engine, wa_id)
    return row["space_id"] if row is not None else None
