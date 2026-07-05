from collections.abc import Sequence

from sqlalchemy import RowMapping, select

from api.repositories.base import BaseRepository
from api.repositories.tables import share_grant
from api.repositories.visibility import Viewer, ViewerContext


class ShareGrantRepository(BaseRepository):
    """The grant itself is the notice record (G5: "共享动作本身作为一条双方可见
    的记录留痕") — owner and helper both see it. Agency doesn't browse grants;
    it only receives the resulting export/thread content.
    """

    table = share_grant

    async def list_visible(self, viewer: ViewerContext) -> Sequence[RowMapping]:
        if viewer.role is Viewer.AGENCY:
            return []
        stmt = self._scoped(select(self.table), viewer.space_id)
        return await self._all(stmt)
