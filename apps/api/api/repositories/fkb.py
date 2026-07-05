from collections.abc import Sequence

from sqlalchemy import RowMapping, select

from api.repositories.base import BaseRepository
from api.repositories.tables import fkb_entry
from api.repositories.visibility import Viewer, ViewerContext


class FkbEntryRepository(BaseRepository):
    """FKB entries belong to the space, not an episode (§3.1 cross-episode
    rule: standards outlive any one helper) — owner and every current
    helper see the same entries. Agency has no access at all: FKB content
    isn't part of G5's minimal domain (summaries + explicitly shared
    threads only).
    """

    table = fkb_entry

    async def list_visible(self, viewer: ViewerContext) -> Sequence[RowMapping]:
        if viewer.role is Viewer.AGENCY:
            return []
        stmt = self._scoped(select(self.table), viewer.space_id)
        return await self._all(stmt)
