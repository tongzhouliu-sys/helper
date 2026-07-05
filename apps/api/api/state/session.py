"""Per-member session state machine (§2.3): IDLE / DRAFT_PENDING(draft_id)
/ CONFIRM_PENDING(task_id), stored at `state:{member_id}` on redis-main
(session bookkeeping, distinct from the draft content itself — see
drafts.py) with a 72h TTL.

Mirrors apps/worker/worker/state/session.py exactly — see drafts.py's
module docstring for why this is a deliberate duplication, not an import.
"""

import json
from dataclasses import dataclass
from typing import Any

from redis.asyncio import Redis
from schemas.enums import SessionState

from api.state.drafts import DraftStore

STATE_TTL_SECONDS = 72 * 3600
_KEY_PREFIX = "state:"


def state_key(member_id: str) -> str:
    return f"{_KEY_PREFIX}{member_id}"


@dataclass(frozen=True)
class StateSnapshot:
    state: SessionState
    draft_id: str | None = None
    confirm_task_id: str | None = None


class DraftConflict(Exception):
    """A draft (or confirmation) is already pending for this member; the
    caller must present the "append to current draft / start a new item"
    choice (build_draft_conflict_prompt) rather than silently overwriting
    or starting a second, concurrent draft (§2.3 conflict rule).
    """

    def __init__(self, snapshot: StateSnapshot) -> None:
        self.snapshot = snapshot
        super().__init__(f"session busy: {snapshot.state.value}")


def build_draft_conflict_prompt(existing_draft_id: str) -> dict[str, Any]:
    """The "补充到当前草稿 / 另起新事项" button payload."""
    return {
        "type": "draft_conflict",
        "existing_draft_id": existing_draft_id,
        "buttons": [
            {"id": "append_to_draft", "title": "补充到当前草稿"},
            {"id": "start_new_item", "title": "另起新事项"},
        ],
    }


class SessionStateMachine:
    def __init__(self, redis_main: Redis) -> None:
        self._redis = redis_main

    async def get_state(self, member_id: str) -> StateSnapshot:
        raw = await self._redis.get(state_key(member_id))
        if raw is None:
            return StateSnapshot(state=SessionState.IDLE)
        data = json.loads(raw)
        return StateSnapshot(
            state=SessionState(data["state"]),
            draft_id=data.get("draft_id"),
            confirm_task_id=data.get("confirm_task_id"),
        )

    async def _write(self, member_id: str, snapshot: StateSnapshot) -> None:
        payload = {
            "state": snapshot.state.value,
            "draft_id": snapshot.draft_id,
            "confirm_task_id": snapshot.confirm_task_id,
        }
        await self._redis.set(state_key(member_id), json.dumps(payload), ex=STATE_TTL_SECONDS)

    async def begin_draft(self, member_id: str, draft_id: str) -> StateSnapshot:
        """IDLE -> DRAFT_PENDING(draft_id). Raises DraftConflict, without
        changing anything, if this member is already mid-draft or
        mid-confirmation."""
        current = await self.get_state(member_id)
        if current.state is not SessionState.IDLE:
            raise DraftConflict(current)
        snapshot = StateSnapshot(state=SessionState.DRAFT_PENDING, draft_id=draft_id)
        await self._write(member_id, snapshot)
        return snapshot

    async def begin_confirm(self, member_id: str, task_id: str) -> StateSnapshot:
        snapshot = StateSnapshot(state=SessionState.CONFIRM_PENDING, confirm_task_id=task_id)
        await self._write(member_id, snapshot)
        return snapshot

    async def resolve_to_idle(self, member_id: str) -> None:
        await self._redis.delete(state_key(member_id))


async def cancel_draft(
    draft_store: DraftStore,
    session: SessionStateMachine,
    member_id: str,
    draft_id: str,
) -> None:
    """G4: cancel destroys the draft outright and returns the member to
    IDLE — nothing is left to read afterward (no soft "cancelled" flag)."""
    await draft_store.delete(member_id, draft_id)
    await session.resolve_to_idle(member_id)
