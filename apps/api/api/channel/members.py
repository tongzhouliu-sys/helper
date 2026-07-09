"""wa_id / google_sub → member routing lookups.

wa_id lookup (§4.5: "wa_id 全局唯一（P4 路由键）"):
  Deliberately outside the BaseRepository/visibility-predicate system because
  this lookup precedes knowing the space_id.

google_sub lookup:
  Used by the Google OAuth callback to find an existing member before
  provisioning a new one.  Same rationale — it's a pre-auth lookup.
"""

from uuid import UUID

from sqlalchemy import RowMapping, select, text
from sqlalchemy.ext.asyncio import AsyncEngine

from api.repositories.tables import member


async def find_member_by_wa_id(engine: AsyncEngine, wa_id: str) -> RowMapping | None:
    """Find a member by WhatsApp number.

    Explicitly filters out rows where wa_id IS NULL to avoid any accidental
    match now that the column is nullable (Google-only accounts have wa_id=NULL).
    """
    stmt = select(member).where(member.c.wa_id == wa_id, member.c.wa_id.is_not(None))
    async with engine.connect() as conn:
        result = await conn.execute(stmt)
        return result.mappings().first()


async def find_space_id_by_wa_id(engine: AsyncEngine, wa_id: str) -> UUID | None:
    row = await find_member_by_wa_id(engine, wa_id)
    return row["space_id"] if row is not None else None


async def find_member_by_google_sub(engine: AsyncEngine, google_sub: str) -> RowMapping | None:
    """Find a member by their stable Google OAuth subject identifier (google_sub)."""
    async with engine.connect() as conn:
        result = await conn.execute(
            text(
                "SELECT * FROM member WHERE google_sub = :sub"
            ),
            {"sub": google_sub},
        )
        return result.mappings().first()
