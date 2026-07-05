from collections.abc import Sequence

from sqlalchemy import RowMapping, select

from api.repositories.base import BaseRepository
from api.repositories.tables import employment_episode, share_grant, summary
from api.repositories.visibility import Viewer, ViewerContext


class SummaryRepository(BaseRepository):
    table = summary

    async def list_visible(self, viewer: ViewerContext) -> Sequence[RowMapping]:
        stmt = self._scoped(select(self.table), viewer.space_id)

        if viewer.role is Viewer.HELPER:
            own_episodes = select(employment_episode.c.id).where(
                employment_episode.c.space_id == viewer.space_id,
                employment_episode.c.helper_member_id == viewer.member_id,
            )
            stmt = stmt.where(self.table.c.episode_id.in_(own_episodes))

        elif viewer.role is Viewer.AGENCY:
            shared_summaries = select(share_grant.c.object_id).where(
                share_grant.c.space_id == viewer.space_id,
                share_grant.c.target == "agency",
                share_grant.c.scope == "summary",
            )
            stmt = stmt.where(self.table.c.id.in_(shared_summaries))

        return await self._all(stmt)
