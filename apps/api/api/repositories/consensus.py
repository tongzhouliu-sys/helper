from collections.abc import Sequence

from sqlalchemy import RowMapping, select

from api.repositories.base import BaseRepository
from api.repositories.tables import consensus_state
from api.repositories.visibility import Viewer, ViewerContext


class ConsensusStateRepository(BaseRepository):
    """A helper's own understanding-confirmation state is theirs alone; the
    owner sees every helper's state (current and past) to track onboarding.
    Agency has no access (not part of G5's minimal domain).
    """

    table = consensus_state

    async def list_visible(self, viewer: ViewerContext) -> Sequence[RowMapping]:
        if viewer.role is Viewer.AGENCY:
            return []
        stmt = self._scoped(select(self.table), viewer.space_id)
        if viewer.role is Viewer.HELPER:
            stmt = stmt.where(self.table.c.helper_member_id == viewer.member_id)
        return await self._all(stmt)
