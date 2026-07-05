"""Owner/helper/agency visibility predicates (§3.4-G2).

G2's rule in one sentence: tenant and visibility filtering happens in
exactly one place — this module plus BaseRepository — and nowhere else;
no other code in the codebase is allowed to hand-write a bare query
against these tables.

Perspectives:
  - owner:  sees every episode in their own space. No further narrowing
    beyond the both/directed value set (both values include the owner;
    the CHECK constraint never allows anything else to be persisted).
  - helper: sees only the episode(s) where *they* are the assigned
    helper. A space can have more than one employment episode over time
    or concurrently (product doc §10, "一家多雇员"); a helper must not
    see another helper's episode just because it shares a space_id.
  - agency: sees nothing by default. Access is entirely mediated by
    share_grant rows (target='agency'); there is no value of `visibility`
    that grants agency access on its own (G5).
"""

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class Viewer(StrEnum):
    OWNER = "owner"
    HELPER = "helper"
    AGENCY = "agency"


@dataclass(frozen=True)
class ViewerContext:
    space_id: UUID
    role: Viewer
    #: required, and meaningful, only for role=HELPER (§ above)
    member_id: UUID | None = None

    def __post_init__(self) -> None:
        if self.role is Viewer.HELPER and self.member_id is None:
            raise ValueError("member_id is required for the helper perspective")


#: Every persisted communication_event has one of these two values (DB CHECK
#: constraint); owner/helper are never excluded by visibility itself.
OWNER_HELPER_VISIBLE_VALUES = ("both", "directed")
