"""wa_id -> member lookup, worker-side mirror of apps/api/api/channel/members.py.

Duplicated rather than imported across apps: api and worker are separate
deployable processes sharing a database, not each other's internals.
"""

from sqlalchemy import RowMapping, select
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.tables import member


async def find_member_by_wa_id(engine: AsyncEngine, wa_id: str) -> RowMapping | None:
    stmt = select(member).where(member.c.wa_id == wa_id)
    async with engine.connect() as conn:
        result = await conn.execute(stmt)
        return result.mappings().first()
