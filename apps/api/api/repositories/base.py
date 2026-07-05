"""Single choke point for tenant filtering (§3.1 principle 3, §3.4-G2).

Every read in this codebase must go through a Select built by a subclass
of BaseRepository. `_scoped` is the one place a space_id predicate gets
attached; nothing downstream is allowed to query these tables directly.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, Select, Table
from sqlalchemy.ext.asyncio import AsyncEngine


class BaseRepository:
    table: Table

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    def _scoped(self, stmt: Select[Any], space_id: UUID) -> Select[Any]:
        """The single point where a query is bound to a tenant (G2)."""
        return stmt.where(self.table.c.space_id == space_id)

    async def _all(self, stmt: Select[Any]) -> Sequence[RowMapping]:
        async with self._engine.connect() as conn:
            result = await conn.execute(stmt)
            return result.mappings().all()
